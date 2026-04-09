"""
WhatsApp Webhook Controller - VERSIÓN BLINDADA (OMNICANAL REAL + ANTI-REBOTE)
"""

import json
import logging
import traceback
import time
from datetime import datetime

from odoo import http
from odoo.http import request
from ..services.gemini_service import GeminiService
from ..services.meta_service import MetaService
from ..services.intent_detection import IntentDetectionService
from ..services.rate_limiter import check_rate_limit
from ..services.keyword_matcher import KeywordMatcher

_logger = logging.getLogger(__name__)

_processed_message_ids = {}

class WhatsAppWebhookController(http.Controller):
    VERIFY_TOKEN = "odoo_whatsapp_verify_token_secure_2024"

    @http.route('/webhook/whatsapp', type='http', auth='public', methods=['GET', 'POST'], csrf=False)
    def whatsapp_webhook(self, **kwargs):
        if request.httprequest.method == 'GET':
            return self._handle_verification(**kwargs)
        
        elif request.httprequest.method == 'POST':
            try:
                raw_data = request.httprequest.data
                payload = json.loads(raw_data.decode('utf-8'))
                
                message_data = self._extract_message_data(payload)
                
                if message_data and message_data.get('text'):
                    message_id = message_data.get('id')
                    
                    now = time.time()
                    if message_id in _processed_message_ids:
                        print(f"[BLOCK] Bloqueando mensaje duplicado (ID: {message_id})", flush=True)
                        return http.Response(json.dumps({'status': 'received'}), status=200, content_type='application/json')
                    
                    _processed_message_ids[message_id] = now
                    
                    for k in list(_processed_message_ids.keys()):
                        if now - _processed_message_ids[k] > 120:
                            del _processed_message_ids[k]

                    print("\n" + "="*50, flush=True)
                    print("[WEBHOOK] NUEVO MENSAJE DE META RECIBIDO", flush=True)

                    numero = message_data.get('from')
                    texto = message_data.get('text')
                    canal = message_data.get('channel').upper()
                    print(f"[OK] CLIENTE ({numero}) DICE POR {canal}: {texto}", flush=True)
                    
                    self._handle_ai_response(message_data)
                    print("="*50 + "\n", flush=True)
                
            except Exception as e:
                print(f"[ERROR] ERROR CRÍTICO EN EL CONTROLADOR: {str(e)}", flush=True)
                traceback.print_exc()
            
            return http.Response(json.dumps({'status': 'received'}), status=200, content_type='application/json')

    def _handle_verification(self, **kwargs):
        hub_verify_token = kwargs.get('hub.verify_token')
        hub_challenge = kwargs.get('hub.challenge')

        if hub_verify_token == self.VERIFY_TOKEN:
            print("[OK] Webhook verificado por Meta con éxito.", flush=True)
            return http.Response(hub_challenge, status=200, content_type='text/plain')
        return http.Response(json.dumps({'error': 'Invalid token'}), status=403, content_type='application/json')

    def _handle_ai_response(self, message_data):
        phone_number = message_data.get('from')
        user_message = message_data.get('text')
        message_id = message_data.get('id')
        channel = message_data.get('channel', 'whatsapp')
        
        if not check_rate_limit(phone_number):
            print(f"[LIMIT] Rate limit: usuario {phone_number} debe esperar. Ignorando mensaje.", flush=True)
            return
        
        if channel == 'whatsapp':
            formatted_phone = phone_number if phone_number.startswith('+') else f'+{phone_number}'
        else:
            formatted_phone = phone_number
        
        print("[CHAT] Obteniendo o creando sesión de chat...", flush=True)
        try:
            ChatSession = request.env['wp_whatsapp.chat_session'].sudo()
            chat_session = ChatSession.create_or_get_session(formatted_phone, None, channel=channel)
            print(f"[OK] Sesión de chat: {chat_session.id} (estado: {chat_session.status}, canal: {channel})", flush=True)
        except Exception as e:
            print(f"[ERROR] ERROR creando sesión: {str(e)}", flush=True)
            chat_session = None
        
        should_escalate = False
        intent_data = None
        escalation_reason = None
        
        if chat_session and chat_session.status == 'awaiting_human':
            print("[WAIT] Conversación ya está esperando a un humano. Guardando mensaje sin respuesta de IA.", flush=True)
            should_escalate = False
        else:
            escalation_keywords_check = KeywordMatcher.detect_escalation_keywords(user_message)
            if escalation_keywords_check['has_escalation_keywords']:
                print(f"[ESCALATE] ESCALACIÓN DIRECTA POR KEYWORDS: {escalation_keywords_check['matched_patterns']}", flush=True)
                should_escalate = True
                escalation_reason = f"Keywords de escalación detectados: urgente/problema/humano"
                intent_data = {
                    'intent': 'speak_with_human',
                    'confidence': 0.95,
                    'requires_escalation': True,
                    'reason': escalation_reason,
                    'severity': 'high'
                }
            else:
                if KeywordMatcher.should_detect_intent(user_message):
                    print("[INTENT] Detectando intención del cliente (Gemini)...", flush=True)
                    try:
                        intent_service = IntentDetectionService(request.env)
                        intent_data = intent_service.detect_intent(user_message)
                        print(f"[DETECTED] Intención: {intent_data.get('intent')} (confianza: {intent_data.get('confidence')})", flush=True)
                        should_escalate, escalation_reason = intent_service.should_escalate(intent_data)
                    except Exception as e:
                        print(f"[ERROR] ERROR detectando intención: {str(e)}", flush=True)
                        intent_data = None
                        should_escalate = False
                else:
                    print("[SIMPLE] Mensaje simple - omitiendo detección de intención", flush=True)
        
        if should_escalate and chat_session:
            print("[ESCALATE_HUMAN] ESCALANDO A HUMANO...", flush=True)
            try:
                chat_session.pause_for_human(escalation_reason or "Customer intent", user_message)
                print("[OK] Sesión pausada, esperando agente humano", flush=True)
                escalation_response = IntentDetectionService(request.env).get_escalation_response(intent_data)
                ai_response = escalation_response
            except Exception as e:
                print(f"[ERROR] ERROR en escalación: {str(e)}", flush=True)
                ai_response = 'Un agente humano revisará tu mensaje en breve.'
        else:
            print("[GEMINI] Conectando con Gemini...", flush=True)
            try:
                gemini_service = GeminiService(request.env)
                ai_response = gemini_service.get_response(user_message, chat_session=chat_session)
                print(f"[RESPONSE] RESPUESTA IA: {ai_response[:100]}...", flush=True)
            except Exception as e:
                print(f"[ERROR] ERROR GEMINI: {str(e)}", flush=True)
                ai_response = 'Lo siento, el sistema está experimentando demoras. ¿Podrías aguardar un momento?'
        
        print(f"[SEND] Enviando respuesta a Meta por {channel.upper()}...", flush=True)
        try:
            meta_service = MetaService(request.env)
            meta_service.send_message(formatted_phone, ai_response, channel=channel) 
            print(f"[SENT] ¡MENSAJE DISPARADO A {channel.upper()}!", flush=True)
        except Exception as e:
            print(f"[ERROR] ERROR META: {str(e)}", flush=True)
        
        print("[DB] Guardando mensaje en base de datos...", flush=True)
        try:
            WhatsAppMessage = request.env['wp_whatsapp.message'].sudo()
            
            message_record = WhatsAppMessage.create({
                'phone_number': formatted_phone,
                'message_id': message_id,
                'message_type': 'text',
                'message_body': user_message,
                'timestamp': int(datetime.now().timestamp()),
                'partner_id': chat_session.partner_id.id if chat_session and chat_session.partner_id else None,
                'chat_session_id': chat_session.id if chat_session else None,
                'processed': True,
            })
            print(f"[OK] Mensaje del cliente guardado: {message_record.id}", flush=True)
            
            if ai_response and not should_escalate:
                ai_record = WhatsAppMessage.create({
                    'phone_number': formatted_phone,
                    'message_id': f"ia_msg_{int(datetime.now().timestamp())}_{message_id[-5:]}",
                    'message_type': 'text',
                    'message_body': f"IA: {ai_response}",
                    'timestamp': int(datetime.now().timestamp()),
                    'chat_session_id': chat_session.id if chat_session else None,
                    'partner_id': chat_session.partner_id.id if chat_session and chat_session.partner_id else None,
                    'processed': True,
                })
                print(f"[OK] Respuesta de IA guardada: {ai_record.id}", flush=True)
                
                if chat_session:
                    chat_session.message_count += 2
            else:
                if chat_session:
                    chat_session.message_count += 1
            
        except Exception as e:
            print(f"[ERROR] ERROR guardando mensaje: {str(e)}", flush=True)

    @staticmethod
    def _extract_message_data(payload):
        try:
            obj_type = payload.get('object')
            entry = payload.get('entry', [{}])[0]

            if obj_type == 'page':
                messaging = entry.get('messaging', [{}])[0]
                message = messaging.get('message', {})
                if message.get('is_echo') or 'app_id' in message:
                    return None
                if not message.get('text'):
                    return None
                return {
                    'from': messaging.get('sender', {}).get('id'),
                    'id': message.get('mid'),
                    'type': 'text',
                    'text': message.get('text'),
                    'channel': 'facebook'
                }

            elif obj_type == 'instagram':
                messaging = entry.get('messaging', [{}])[0]
                message = messaging.get('message', {})
                if message.get('is_echo') or 'app_id' in message:
                    return None
                if not message.get('text'):
                    return None
                return {
                    'from': messaging.get('sender', {}).get('id'),
                    'id': message.get('mid'),
                    'type': 'text',
                    'text': message.get('text'),
                    'channel': 'instagram'
                }

            elif obj_type == 'whatsapp_business_account':
                changes = entry.get('changes', [{}])[0]
                value = changes.get('value', {})
                messages = value.get('messages', [])
                if not messages:
                    return None
                message = messages[0]
                message_data = {
                    'from': message.get('from'),
                    'id': message.get('id'),
                    'type': message.get('type'),
                    'text': None,
                    'channel': 'whatsapp'
                }
                if message.get('type') == 'text':
                    message_data['text'] = message.get('text', {}).get('body')
                return message_data
                
            return None

        except Exception as e:
            print(f"[ERROR] Error extrayendo datos del webhook: {e}", flush=True)
            return None

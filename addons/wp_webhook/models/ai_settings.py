"""
Modelo de Configuración de IA para WhatsApp

Modelo transitorio para configurar ajustes de WhatsApp e IA
"""

from odoo import models, fields, api
from odoo.exceptions import ValidationError
import logging

_logger = logging.getLogger(__name__)


class WhatsAppAISettings(models.TransientModel):
    """Modelo de configuración para WhatsApp e Integración de IA"""
    
    _name = 'wp_whatsapp.ai_settings'
    _description = 'WhatsApp AI Settings'
    
    gemini_api_key = fields.Char(
        string='Google Gemini API Key',
        help='Get your API key from https://aistudio.google.com/app/apikeys'
    )
    
    gemini_model = fields.Char(
        string='Gemini Model',
        default='gemini-pro',
        help='Model name (e.g., gemini-pro, gemini-1.5-pro)'
    )
    
    system_prompt = fields.Text(
        string='System Prompt',
        default='Eres un asistente de ventas profesional. Responde brevemente (máximo 2 párrafos).',
        help='Instructions for the AI assistant'
    )
    
    meta_access_token = fields.Char(
        string='Meta WhatsApp Access Token',
        help='Get your token from Facebook Developer Console'
    )
    
    meta_business_account_id = fields.Char(
        string='Meta Business Account ID',
        help='Your WhatsApp Business Account ID'
    )
    
    @api.model
    def default_get(self, fields_list):
        """Cargar valores actuales desde parámetros de configuración"""
        result = super().default_get(fields_list)
        
        params = self.env['ir.config_parameter'].sudo()
        
        if 'gemini_api_key' in fields_list:
            result['gemini_api_key'] = params.get_param('wp_webhook.gemini_api_key', '')
        if 'gemini_model' in fields_list:
            result['gemini_model'] = params.get_param('wp_webhook.gemini_model', 'gemini-pro')
        if 'system_prompt' in fields_list:
            result['system_prompt'] = params.get_param(
                'wp_webhook.system_prompt',
                'Eres un asistente de ventas profesional. Responde brevemente (máximo 2 párrafos).'
            )
        if 'meta_access_token' in fields_list:
            result['meta_access_token'] = params.get_param('wp_webhook.meta_access_token', '')
        if 'meta_business_account_id' in fields_list:
            result['meta_business_account_id'] = params.get_param('wp_webhook.meta_business_account_id', '')
        
        return result
    
    def save_settings(self):
        """Guardar configuración en parámetros de configuración"""
        params = self.env['ir.config_parameter'].sudo()
        
        try:
            params.set_param('wp_webhook.gemini_api_key', self.gemini_api_key or '')
            params.set_param('wp_webhook.gemini_model', self.gemini_model or 'gemini-pro')
            params.set_param('wp_webhook.system_prompt', self.system_prompt or '')
            params.set_param('wp_webhook.meta_access_token', self.meta_access_token or '')
            params.set_param('wp_webhook.meta_business_account_id', self.meta_business_account_id or '')
            
            _logger.info('WhatsApp AI settings saved successfully')
            
        except Exception as e:
            _logger.error(f'Error saving settings: {str(e)}', exc_info=True)
            raise ValidationError(f'Error saving settings: {str(e)}')
    
    def test_gemini_connection(self):
        """Probar conexión a Gemini API"""
        if not self.gemini_api_key:
            raise ValidationError('Gemini API Key is required')
        
        try:
            from ..services.gemini_service import GeminiService
            service = GeminiService(self.env)
            
            if service.test_connection():
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': 'Success',
                        'message': 'Gemini connection test passed!',
                        'type': 'success',
                        'sticky': False,
                    }
                }
            else:
                raise ValidationError('Gemini connection test failed')
        except Exception as e:
            raise ValidationError(f'Error testing Gemini connection: {str(e)}')
    
    def test_meta_connection(self):
        """Probar conexión a Meta API"""
        if not self.meta_access_token or not self.meta_business_account_id:
            raise ValidationError('Meta Access Token and Business Account ID are required')
        
        try:
            from ..services.meta_service import MetaService
            service = MetaService(self.env)
            
            if service.test_connection():
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': 'Success',
                        'message': 'Meta connection test passed!',
                        'type': 'success',
                        'sticky': False,
                    }
                }
            else:
                raise ValidationError('Meta connection test failed')
        except Exception as e:
            raise ValidationError(f'Error testing Meta connection: {str(e)}')

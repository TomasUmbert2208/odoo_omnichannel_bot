"""Smart Intent Detection - Pattern matching sin API para reducir API calls"""

import re
import logging

_logger = logging.getLogger(__name__)


class KeywordMatcher:
    """Detecta intenciones basadas en keywords ANTES de llamar a Gemini"""
    
    ESCALATION_KEYWORDS = {
        'escalation': [
            r'(habla.*humano|humano|agente|persona|operador|atencion|support)',
            r'(quiero.*persona|persona.*viva|quiero.*hablar)',
            r'(ayuda.*ahora|urgente|emergencia|crisis|problema.*grave)',
            r'(reclamo|queja|insatisfecho|molesto|furioso)',
            r'(reembolso|devolucion|dinero|refund)',
            r'(factura|pago|billing|cobro)',
            r'(tecnico|error|bug|falla|problema.*tecnico)',
        ]
    }
    
    GENERAL_KEYWORDS = {
        'greeting': [
            r'^(hola|hi|buenos|buenas|saludos|que tal|como estan)',
        ],
        'simple_question': [
            r'(cual|cuanto|que|cuando|como|donde|quien)\s*[es|son|está|están|fue|fueron]',
        ],
        'thanks': [
            r'(gracias|thanks|ok|vale|bueno|perfecto|genial|excelente)',
        ]
    }
    
    @staticmethod
    def detect_escalation_keywords(text):
        """
        Busca keywords de escalación
        
        Args:
            text: Texto del mensaje
            
        Returns:
            dict: {'has_escalation_keywords': bool, 'matched_patterns': list}
        """
        text_lower = text.lower()
        matched = []
        
        for pattern_list in KeywordMatcher.ESCALATION_KEYWORDS.values():
            for pattern in pattern_list:
                if re.search(pattern, text_lower):
                    matched.append(pattern)
        
        return {
            'has_escalation_keywords': len(matched) > 0,
            'matched_patterns': matched
        }
    
    @staticmethod
    def is_likely_simple_message(text):
        """
        Determina si es un mensaje simple que NO necesita intent detection
        
        Args:
            text: Texto del mensaje
            
        Returns:
            bool: True si es simple y NO necesita Gemini
        """
        text_lower = text.lower()
        text_len = len(text)
        
        if text_len < 10:
            return True
        
        for pattern_list in KeywordMatcher.GENERAL_KEYWORDS.values():
            for pattern in pattern_list:
                if re.match(pattern, text_lower):
                    return True
        
        return False
    
    @staticmethod
    def should_detect_intent(text):
        """
        Determina si NECESITA llamar a Gemini para detectar intención
        
        Args:
            text: Texto del mensaje
            
        Returns:
            bool: True si debe detectarse con Gemini
        """
        if KeywordMatcher.detect_escalation_keywords(text)['has_escalation_keywords']:
            return True
        
        if KeywordMatcher.is_likely_simple_message(text):
            return False
        
        return True

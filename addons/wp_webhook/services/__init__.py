"""AI Service - Abstracción para servicios de IA"""

import logging

_logger = logging.getLogger(__name__)


class AIService:
    """Servicio base para IA - abstracción para múltiples providers"""
    
    def __init__(self, env):
        self.env = env
    
    def get_response(self, user_message, system_prompt=None):
        """
        Obtiene respuesta de IA
        
        Args:
            user_message: Mensaje del usuario
            system_prompt: Instrucciones del sistema (opcional)
        
        Returns:
            str: Respuesta de IA
        """
        raise NotImplementedError("Debe implementar get_response()")
    
    def _get_config(self, key, default=None):
        """Obtiene configuración desde ir.config_parameter"""
        try:
            param = self.env['ir.config_parameter'].sudo().get_param(f'wp_webhook.{key}')
            return param or default
        except Exception as e:
            _logger.warning(f'Error obteniendo config {key}: {str(e)}')
            return default

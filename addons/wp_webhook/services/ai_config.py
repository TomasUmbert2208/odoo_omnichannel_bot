"""AI Configuration Service - Gestiona parámetros de IA"""

import logging

_logger = logging.getLogger(__name__)


class AIConfig:
    """Clase helper para gestionar configuración de IA"""
    
    CONFIG_KEYS = {
        'gemini_api_key': {
            'description': 'Google Gemini API Key',
            'type': 'password',
        },
        'gemini_model': {
            'description': 'Modelo de Gemini',
            'type': 'string',
            'default': 'gemini-pro',
        },
        'system_prompt': {
            'description': 'Instrucciones para el asistente de IA',
            'type': 'text',
            'default': 'Eres un asistente de ventas profesional. Responde brevemente (máximo 2 párrafos).',
        },
        'meta_access_token': {
            'description': 'Meta WhatsApp Access Token',
            'type': 'password',
        },
        'meta_business_account_id': {
            'description': 'Meta Business Account ID',
            'type': 'string',
        },
    }
    
    def __init__(self, env):
        self.env = env
    
    @staticmethod
    def get_param(env, key, default=None):
        """
        Obtiene un parámetro de configuración
        
        Args:
            env: Odoo environment
            key: Clave del parámetro (sin prefijo wp_webhook.)
            default: Valor por defecto
        
        Returns:
            str: Valor del parámetro o default
        """
        try:
            return env['ir.config_parameter'].sudo().get_param(f'wp_webhook.{key}', default)
        except Exception as e:
            _logger.warning(f'Error obteniendo parámetro {key}: {str(e)}')
            return default
    
    @staticmethod
    def set_param(env, key, value):
        """
        Establece un parámetro de configuración
        
        Args:
            env: Odoo environment
            key: Clave del parámetro (sin prefijo wp_webhook.)
            value: Nuevo valor
        """
        try:
            env['ir.config_parameter'].sudo().set_param(f'wp_webhook.{key}', value)
            _logger.info(f'Parámetro {key} actualizado')
        except Exception as e:
            _logger.error(f'Error actualizando parámetro {key}: {str(e)}')
            raise
    
    @staticmethod
    def init_defaults(env):
        """
        Inicializa parámetros por defecto si no existen
        
        Args:
            env: Odoo environment
        """
        for key, config in AIConfig.CONFIG_KEYS.items():
            current_value = AIConfig.get_param(env, key)
            if not current_value and 'default' in config:
                AIConfig.set_param(env, key, config['default'])
                _logger.info(f'Parámetro {key} inicializado con valor por defecto')

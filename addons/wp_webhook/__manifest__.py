{
    'name': 'WhatsApp Webhook Integration',
    'version': '18.0.1.0.0',
    'category': 'Integration',
    'author': 'Omnichannel Dev Team',
    'summary': 'Meta WhatsApp Webhook Handler for Omnichannel Integration',
    'description': 'Meta WhatsApp Webhook Handler for Omnichannel Integration',
    'depends': ['base', 'crm', 'mail', 'web'],
    'data': [
        'security/ir.model.access.csv',
        'views/ai_settings_views.xml',
        'views/chat_session_views.xml',
        'views/whatsapp_message_views.xml',
    ],
    'external_dependencies': {
        'python': ['requests'],
    },
    'installable': True,
    'auto_install': False,
    'application': True,
    'license': 'LGPL-3',
}

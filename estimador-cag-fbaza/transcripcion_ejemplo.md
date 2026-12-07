# Petición de ejemplo (input de prueba)

Petición ficticia usada como ejemplo del body del endpoint `POST /api/v1/estimate` (Sesión 4: contrato tipado, ya no texto libre).

---

## Cómo usarla

```bash
curl -X POST http://localhost:8000/api/v1/estimate \
  -H "Content-Type: application/json" \
  -d '{
    "description": "En la reunion con el equipo de marketing, el cliente explico que necesita una landing page con formulario de contacto, integracion con su CRM actual (HubSpot), y una seccion de blog con editor WYSIWYG. El plazo ideal seria tenerlo listo en 4 semanas. El diseno ya existe en Figma.",
    "project_type": "web_saas",
    "detail_level": "medium",
    "output_format": "line_items"
  }'
```

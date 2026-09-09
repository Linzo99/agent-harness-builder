# Error Codes Reference

> For developers and integration engineers troubleshooting HTTP responses and runtime errors.

This page documents standard HTTP status codes, error payloads, and diagnostic scenarios across the Agent Builder API.

## HTTP Status Codes

| Status Code | Meaning | Common Cause | Citation | Resolution |
|---|---|---|---|---|
| `400 Bad Request` | Malformed Request | Missing required header such as `X-Agent-Id` or invalid JSON body. | `app/api/v1/deps.py:66` | Provide required headers and verify JSON payload syntax. |
| `401 Unauthorized` | Authentication Failed | Missing or expired Supabase JWT token in `Authorization: Bearer`, or failed webhook signature verification. | `app/api/v1/deps.py:32, 38, 43`, `app/services/channels/base.py:62` | Refresh Supabase authentication session or verify channel webhook secret. |
| `403 Forbidden` | Access Denied | Authenticated user is not the owner of the requested agent (`agent_id`). | `app/api/v1/deps.py:69` | Ensure the user account owns the target agent record. |
| `404 Not Found` | Resource Not Found | Target agent ID, knowledge base (`kb_id`), or workflow does not exist. | `app/context.py:17, 71`, `app/api/v1/admin/knowledge.py:75` | Check the resource identifier against database records. |
| `422 Unprocessable Entity` | Schema Validation Error | Request body fields failed Pydantic model validation. | FastAPI standard validation | Inspect response `detail` array for specific field errors. |
| `503 Service Unavailable` | Subsystem Disabled | `POST /api/v1/scheduler/run` invoked while `settings.scheduler_secret` is empty. | `app/api/v1/scheduler.py:27` | Configure `SCHEDULER_SECRET` in environment variables. |

## Error Response Structure

All error responses adhere to FastAPI's standard JSON structure:

```json
{
  "detail": "Missing X-Agent-Id header"
}
```

For validation failures (`422`), `detail` returns an array of validation issue objects:

```json
{
  "detail": [
    {
      "loc": ["body", "user_phone"],
      "msg": "field required",
      "type": "value_error.missing"
    }
  ]
}
```

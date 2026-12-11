# ============================================================
# Security Headers
# ============================================================
# chatbot.conf 등 server 블록 안에서 include 로 사용

add_header X-Frame-Options "SAMEORIGIN" always;
add_header X-Content-Type-Options "nosniff" always;
add_header X-XSS-Protection "1; mode=block" always;
add_header Referrer-Policy "strict-origin-when-cross-origin" always;
# CSP: FastAPI Swagger UI / ReDoc load swagger-ui-dist and redoc assets from
# cdn.jsdelivr.net. Whitelisting the CDN keeps the UI functional without
# having to self-host those bundles inside each service image.
add_header Content-Security-Policy "default-src 'self'; script-src 'self' 'unsafe-inline' 'unsafe-eval' https://cdn.jsdelivr.net; style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; img-src 'self' data: https://cdn.jsdelivr.net https://fastapi.tiangolo.com; font-src 'self' data: https://cdn.jsdelivr.net; worker-src 'self' blob:;" always;

# CORS
add_header Access-Control-Allow-Origin "*" always;
add_header Access-Control-Allow-Methods "GET, POST, PUT, DELETE, OPTIONS" always;
add_header Access-Control-Allow-Headers "Authorization, Content-Type, X-Requested-With" always;

if ($request_method = 'OPTIONS') {
    return 204;
}

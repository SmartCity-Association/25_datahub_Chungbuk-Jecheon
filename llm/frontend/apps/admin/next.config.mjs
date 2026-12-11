/** @type {import('next').NextConfig} */
const nextConfig = {
  output: "standalone",
  transpilePackages: ["chat-sdk"],
  typescript: {
    ignoreBuildErrors: true,
  },
  eslint: {
    ignoreDuringBuilds: true,
  },

  async rewrites() {
    const apiDevUrl =
      process.env.ADMIN_API_INTERNAL_URL ??
      (process.env.NODE_ENV === 'production'
        ? 'http://admin-api:8003'
        : process.env.ADMIN_API_DEV_URL);
    if (!apiDevUrl) return [];
    return [
      {
        source: '/api/admin/:path*',
        destination: `${apiDevUrl}/:path*`,
      },
      // 관리자 채팅 토큰 발급/갱신/로그아웃.
      // 배포에서는 게이트웨이가 /api/chat/auth/* → admin-api /auth/chat/* 로 보내지만
      // (gateway/conf.d/chatbot.conf), admin 콘솔은 게이트웨이 뒤가 아니라 자체 오리진으로
      // 서비스되므로 같은 매핑을 여기서도 해줘야 브라우저 호출이 404가 되지 않는다.
      // 범위를 auth 아래로 한정한다 — /api/chat/* 전체를 넘기면 챗봇 BFF 라우트가 우회된다.
      {
        source: '/api/chat/auth/:path*',
        destination: `${apiDevUrl}/auth/chat/:path*`,
      },
    ];
  },
};

export default nextConfig;

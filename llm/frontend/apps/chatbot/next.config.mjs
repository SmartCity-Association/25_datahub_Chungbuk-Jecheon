import { createRequire } from 'module'
const require = createRequire(import.meta.url)

/** @type {import('next').NextConfig} */
const nextConfig = {
  output: 'standalone',
  transpilePackages: ['chat-sdk'],
  typescript: {
    ignoreBuildErrors: true,
  },
  eslint: {
    ignoreDuringBuilds: true,
  },

  /**
   * @see https://react-svgr.com/docs/next/
   */
  webpack(config, { webpack }) {
    // context에서 webpack을 구조분해 할당으로 가져옵니다.
    // 1. DefinePlugin 설정 (빌드 ID 주입)
    config.plugins.push(
      new webpack.DefinePlugin({
        'process.env.NEXT_PUBLIC_BUILD_ID': JSON.stringify(config.buildId),
      })
    )
    // 2. SVG 설정
    const fileLoaderRule = config.module.rules.find((rule) => rule.test?.test?.('.svg'))
    config.module.rules.push(
      {
        ...fileLoaderRule,
        test: /\.svg$/i,
        resourceQuery: /url/, // *.svg?url
      },
      {
        test: /\.svg$/i,
        issuer: fileLoaderRule.issuer,
        resourceQuery: { not: [...(fileLoaderRule.resourceQuery?.not || []), /url/] },
        use: [require.resolve('@svgr/webpack')],
      }
    )
    fileLoaderRule.exclude = /\.svg$/i
    return config
  },
}

export default nextConfig

import localFont from "next/font/local";

export const pretendard = localFont({
  src: [
    {
      path: "./woff/Pretendard-Thin.woff",
      style: "normal",
      weight: "100",
    },
    {
      path: "./woff/Pretendard-ExtraLight.woff",
      style: "normal",
      weight: "200",
    },
    {
      path: "./woff/Pretendard-Light.woff",
      style: "normal",
      weight: "300",
    },
    {
      path: "./woff/Pretendard-Regular.woff",
      style: "normal",
      weight: "400",
    },
    {
      path: "./woff/Pretendard-Medium.woff",
      style: "normal",
      weight: "500",
    },
    {
      path: "./woff/Pretendard-SemiBold.woff",
      style: "normal",
      weight: "600",
    },
    {
      path: "./woff/Pretendard-Bold.woff",
      style: "normal",
      weight: "700",
    },
    {
      path: "./woff/Pretendard-ExtraBold.woff",
      style: "normal",
      weight: "800",
    },
    {
      path: "./woff/Pretendard-Black.woff",
      style: "normal",
      weight: "900",
    },
  ],
  variable: "--font-pretendard",
  display: "fallback",
  preload: true,
});

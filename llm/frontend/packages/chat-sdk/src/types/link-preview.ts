export type LinkPreview = {
  title: string | null
  description: string | null
  image: string // 항상 값 존재(없으면 DEFAULT_OG_IMAGE)
  siteName: string | null
}

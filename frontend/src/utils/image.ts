/**
 * 上传前在浏览器里把图片缩小。
 *
 * 手机直出照片 3~6MB，原样传上去：慢、占 /data，而且页面里显示尺寸只有一百来像素。
 * 长边压到 1400 / JPEG 0.85 之后通常 200~500KB，肉眼几乎看不出差别。
 *
 * 失败（解码不了、canvas 不可用）就退回原文件，让后端去判类型——
 * 压缩是优化，不该成为「传不上去」的原因。
 */
const MAX_SIDE = 1400
const QUALITY = 0.85

export async function shrinkImage(file: File): Promise<Blob> {
  if (!file.type.startsWith('image/')) return file
  try {
    const bitmap = await createImageBitmap(file)
    const scale = Math.min(1, MAX_SIDE / Math.max(bitmap.width, bitmap.height))
    const width = Math.round(bitmap.width * scale)
    const height = Math.round(bitmap.height * scale)

    const canvas = document.createElement('canvas')
    canvas.width = width
    canvas.height = height
    const ctx = canvas.getContext('2d')
    if (!ctx) return file
    ctx.drawImage(bitmap, 0, 0, width, height)
    bitmap.close?.()

    const blob = await new Promise<Blob | null>((resolve) =>
      canvas.toBlob((result) => resolve(result), 'image/jpeg', QUALITY),
    )
    return blob ?? file
  } catch {
    return file
  }
}

/** 给 FormData 用的文件名：固定 .jpg，后端按文件头判类型，不依赖扩展名 */
export function uploadName(prefix: string): string {
  return `${prefix}-${Date.now()}.jpg`
}

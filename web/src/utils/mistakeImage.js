import { compressImage } from './image'

const MAX_BYTES = 5 * 1024 * 1024

// Check the container before asking the browser to decode it. An extension or
// a clipboard MIME alone is not enough. The server still validates each upload.
async function imageType(file) {
  const bytes = new Uint8Array(await file.slice(0, 12).arrayBuffer())
  const head = String.fromCharCode(...bytes)
  if (head.startsWith('\xff\xd8\xff')) return 'image/jpeg'
  if (head.startsWith('\x89PNG\r\n\x1a\n')) return 'image/png'
  if (head.startsWith('RIFF') && head.slice(8) === 'WEBP') return 'image/webp'
  return null
}

export async function prepareMistakeImage(file) {
  if (!file.size || file.size > MAX_BYTES) throw new Error('请选择非空且不超过 5 MB 的图片')
  const type = await imageType(file)
  if (!type || (file.type && type !== file.type)) throw new Error('仅支持 JPG、PNG 或 WebP 图片')
  const image = await compressImage(file, 2048, 0.92).catch((error) => {
    if (error instanceof RangeError) throw error
    throw new Error('无法读取图片，请重新选择')
  })
  if (image.size > MAX_BYTES) throw new Error('图片处理后仍超过 5 MB，请裁剪后重试')
  return image
}

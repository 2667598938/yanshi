// 在本地重新绘制图片，移除原文件名和 EXIF 信息。透明区域按附件服务的白底处理。
export async function compressImage(file, maxEdge = 1280, quality = 0.82) {
  const url = URL.createObjectURL(file)
  try {
    const img = new Image()
    await new Promise((resolve, reject) => {
      img.onload = resolve
      img.onerror = () => reject(new Error('图片读取失败'))
      img.src = url
    })
    const { naturalWidth: width, naturalHeight: height } = img
    if (!width || !height) throw new Error('图片解码失败')
    if (width * height > 4096 * 4096) throw new RangeError('图片像素过多，请先裁剪')
    await img.decode()
    const scale = Math.min(1, maxEdge / Math.max(width, height))
    const canvas = document.createElement('canvas')
    canvas.width = Math.max(1, Math.round(width * scale))
    canvas.height = Math.max(1, Math.round(height * scale))
    const ctx = canvas.getContext('2d')
    if (!ctx) throw new Error('图片处理不可用')
    ctx.fillStyle = '#fff'
    ctx.fillRect(0, 0, canvas.width, canvas.height)
    ctx.drawImage(img, 0, 0, canvas.width, canvas.height)
    return await new Promise((resolve, reject) => {
      canvas.toBlob(
        (blob) => (blob?.size ? resolve(blob) : reject(new Error('图片压缩失败'))),
        'image/jpeg',
        quality,
      )
    })
  } finally {
    URL.revokeObjectURL(url)
  }
}

export function blobToDataUrl(blob) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(reader.result)
    reader.onerror = reject
    reader.readAsDataURL(blob)
  })
}

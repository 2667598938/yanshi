import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { prepareMistakeImage } from '../src/utils/mistakeImage'

const png = Uint8Array.of(137, 80, 78, 71, 13, 10, 26, 10)
const jpeg = Uint8Array.of(255, 216, 255, 224)
const webp = 'RIFF1234WEBP'
const file = (bytes, type) => new Blob([bytes], { type })
let canvas, ctx, image, result

beforeEach(() => {
  result = file(jpeg, 'image/jpeg')
  ctx = { fillRect: vi.fn(), drawImage: vi.fn() }
  canvas = {
    getContext: () => ctx,
    toBlob: vi.fn((cb) => cb(result)),
  }
  image = { naturalWidth: 3000, naturalHeight: 1500, decode: vi.fn().mockResolvedValue(undefined) }
  Object.defineProperty(image, 'src', {
    set() {
      image.onload()
    },
  })
  vi.stubGlobal(
    'Image',
    class {
      constructor() {
        return image
      }
    },
  )
  vi.stubGlobal('document', { createElement: () => canvas })
  vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:local')
  vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {})
})
afterEach(() => vi.restoreAllMocks())

it.each([
  [png, 'image/png'],
  [jpeg, 'image/jpeg'],
  [webp, 'image/webp'],
  [jpeg, ''],
])('检查签名后白底缩放、转为 JPEG 并释放临时地址 %s %s', async (bytes, type) => {
  const original = file(bytes, type)
  expect(await prepareMistakeImage(original)).toBe(result)
  expect(ctx.fillStyle).toBe('#fff')
  expect(ctx.fillRect).toHaveBeenCalledWith(0, 0, 2048, 1024)
  expect(ctx.drawImage).toHaveBeenCalledWith(image, 0, 0, 2048, 1024)
  expect(canvas.toBlob).toHaveBeenCalledWith(expect.any(Function), 'image/jpeg', 0.92)
  expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:local')
})
it('窄图不被放大，长图短边至少保留一个像素', async () => {
  image.naturalWidth = 1
  image.naturalHeight = 80
  await prepareMistakeImage(file(png, 'image/png'))
  expect(canvas.width).toBe(1)
  expect(canvas.height).toBe(80)
  image.naturalHeight = 5000
  await prepareMistakeImage(file(png, 'image/png'))
  expect(canvas.width).toBe(1)
  expect(canvas.height).toBe(2048)
})
it('空文件、超限文件、伪装和 MIME 冲突在解码前拦截', async () => {
  for (const bad of [
    file('', 'image/png'),
    file('<svg/>', 'image/png'),
    file(webp, 'image/jpeg'),
    file(new Uint8Array(5 * 1024 * 1024 + 1), 'image/jpeg'),
  ]) {
    await expect(prepareMistakeImage(bad)).rejects.toThrow()
  }
  expect(URL.createObjectURL).not.toHaveBeenCalled()
})
it('解码、画布、编码异常或产物超限都不保留临时地址', async () => {
  const original = file(png, 'image/png')
  image.decode.mockRejectedValueOnce(new Error('bad data'))
  await expect(prepareMistakeImage(original)).rejects.toThrow('无法读取图片')
  canvas.toBlob.mockImplementationOnce((cb) => cb(null))
  await expect(prepareMistakeImage(original)).rejects.toThrow('无法读取图片')
  result = file(new Uint8Array(5 * 1024 * 1024 + 1), 'image/jpeg')
  await expect(prepareMistakeImage(original)).rejects.toThrow('仍超过')
  canvas.getContext = () => null
  await expect(prepareMistakeImage(original)).rejects.toThrow('无法读取图片')
  expect(URL.revokeObjectURL).toHaveBeenCalledTimes(4)
})

it('超出像素预算时不进行显式解码或绘制', async () => {
  image.naturalHeight = 8192
  await expect(prepareMistakeImage(file(png, 'image/png'))).rejects.toThrow('像素过多')
  expect(image.decode).not.toHaveBeenCalled()
  expect(ctx.drawImage).not.toHaveBeenCalled()
  expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:local')
})

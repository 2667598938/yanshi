import credits from './campus-photo-credits.json'
// 七所梦校配置：校徽、校园雪景、主题色、校训
// 第二批扩充到十二所：新增 5 所的校徽暂用纹章占位（与北航同款做法）。
// 原因：4 张 JPG 校徽（南理工/齐大/中南/东南）因 GitHub 连接器只传 UTF-8 文本、
// 传二进制会损坏字节，无法随分支推送；本地 JPG 文件留着不动，拿到可传的途径后再换回实拍校徽。
// 风景照原型里没有真图（12 所共用 7 张照片轮换），先用纹章占位并标 assetsPending，
// 待真实照片补齐后把 view 换成实拍、去掉标记。不要拿别校照片冒充。
import logoTsinghua from '../assets/schools/logo-tsinghua.jpg'
import logoPku from '../assets/schools/logo-pku.jpg'
import logoNju from '../assets/schools/logo-nju.jpg'
import logoFudan from '../assets/schools/logo-fudan.jpg'
import logoSjtu from '../assets/schools/logo-sjtu.jpg'
import logoUstc from '../assets/schools/logo-ustc.jpg'
import logoZju from '../assets/schools/logo-zju.jpg'
import viewTsinghua from '../assets/schools/view-tsinghua.jpg'
import viewPku from '../assets/schools/view-pku.jpg'
import viewNju from '../assets/schools/view-nju.jpg'
import viewFudan from '../assets/schools/view-fudan.jpg'
import viewSjtu from '../assets/schools/view-sjtu.jpg'
import viewUstc from '../assets/schools/view-ustc.jpg'
import viewZju from '../assets/schools/view-zju.jpg'

// 纹章占位图（原型 fallbackLogo 的做法）：品牌底色 + 简称白字，明确不是实拍。
function crest(short, color, w = 1200, h = 750) {
  const font = Math.round(Math.min(w / (short.length + 1.2), h / 3.2))
  const svg =
    `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}">` +
    `<rect width="100%" height="100%" fill="${color}"/>` +
    `<text x="50%" y="52%" font-size="${font}" fill="#fff" text-anchor="middle" dominant-baseline="middle" font-family="serif">${short}</text>` +
    `<text x="50%" y="88%" font-size="${Math.round(h / 22)}" fill="rgba(255,255,255,.75)" text-anchor="middle" font-family="sans-serif">校园风景照待补</text></svg>`
  return `data:image/svg+xml;utf8,${encodeURIComponent(svg)}`
}

export const SCHOOLS = [
  {
    key: 'tsinghua',
    name: '清华大学',
    short: '清华',
    city: '北京',
    logo: logoTsinghua,
    view: viewTsinghua,
    color: '#7c3aed',
    motto: '自强不息，厚德载物',
  },
  {
    key: 'pku',
    name: '北京大学',
    short: '北大',
    city: '北京',
    logo: logoPku,
    view: viewPku,
    color: '#a3262e',
    motto: '思想自由，兼容并包',
  },
  {
    key: 'nju',
    name: '南京大学',
    short: '南大',
    city: '南京',
    logo: logoNju,
    view: viewNju,
    color: '#7e3ff2',
    motto: '诚朴雄伟，励学敦行',
  },
  {
    key: 'fudan',
    name: '复旦大学',
    short: '复旦',
    city: '上海',
    logo: logoFudan,
    view: viewFudan,
    color: '#0e419c',
    motto: '博学而笃志，切问而近思',
  },
  {
    key: 'sjtu',
    name: '上海交通大学',
    short: '上交',
    city: '上海',
    logo: logoSjtu,
    view: viewSjtu,
    color: '#b32222',
    motto: '饮水思源，爱国荣校',
  },
  {
    key: 'ustc',
    name: '中国科学技术大学',
    short: '中科大',
    city: '合肥',
    logo: logoUstc,
    view: viewUstc,
    color: '#16407f',
    motto: '红专并进，理实交融',
  },
  {
    key: 'zju',
    name: '浙江大学',
    short: '浙大',
    city: '杭州',
    logo: logoZju,
    view: viewZju,
    color: '#0058a8',
    motto: '求是创新',
  },
  // 第二批新增 5 所：风景照待补（assetsPending）；校徽 5 所全用纹章占位
  // （北航在原型里没有 logo 链接；其余 4 所的 JPG 校徽因连接器无法传二进制、
  // 暂不引用本地 JPG 文件，拿到可传的途径后再换回实拍校徽）。
  {
    key: 'njust',
    name: '南京理工大学',
    short: '南理工',
    city: '南京',
    logo: crest('南理工', '#5b21b6', 400, 400),
    view: crest('南理工', '#5b21b6'),
    color: '#5b21b6',
    motto: '进德修业，志道鼎新',
    assetsPending: true,
  },
  {
    key: 'qqu',
    name: '齐齐哈尔大学',
    short: '齐大',
    city: '齐齐哈尔',
    logo: crest('齐大', '#1d4ed8', 400, 400),
    view: crest('齐大', '#1d4ed8'),
    color: '#1d4ed8',
    motto: '养正毓德，精存自生',
    assetsPending: true,
  },
  {
    key: 'csu',
    name: '中南大学',
    short: '中南',
    city: '长沙',
    logo: crest('中南', '#0369a1', 400, 400),
    view: crest('中南', '#0369a1'),
    color: '#0369a1',
    motto: '知行合一，经世致用',
    assetsPending: true,
  },
  {
    key: 'seu',
    name: '东南大学',
    short: '东南',
    city: '南京',
    logo: crest('东南', '#0f766e', 400, 400),
    view: crest('东南', '#0f766e'),
    color: '#0f766e',
    motto: '止于至善',
    assetsPending: true,
  },
  {
    key: 'buaa',
    name: '北京航空航天大学',
    short: '北航',
    city: '北京',
    logo: crest('北航', '#1e40af', 400, 400),
    view: crest('北航', '#1e40af'),
    color: '#1e40af',
    motto: '德才兼备，知行合一',
    assetsPending: true,
  },
]

// This preview is opt-in. It is not public-release clearance for these photographs.
if (import.meta.env.VITE_STAGING_CAMPUS_PHOTOS === '1') {
  const files = import.meta.glob('../assets/staging-campus/*.jpg', {
    eager: true,
    import: 'default',
  })
  for (const row of SCHOOLS) {
    const image = files[`../assets/staging-campus/${row.key}.jpg`]
    if (image && credits[row.key])
      Object.assign(row, { view: image, assetsPending: false, photoCredit: credits[row.key] })
  }
}

export function resolveCampusPhotos(row, local = {}) {
  const uploaded = [
    ...new Set(
      (row.album_keys || []).filter((key) => key && key !== row.logo_key && key !== local.logo),
    ),
  ]
  const fallback =
    !local.assetsPending && local.view && local.view !== local.logo ? [local.view] : []
  const album = uploaded.length ? uploaded : fallback
  // The API flag is an inventory hint, not an image. Never show a real-image badge without a usable source.
  return {
    album,
    view: album[0] || local.view || '',
    hasRealAlbum: uploaded.length > 0,
    serverAssetsPending: row.assets_pending ?? null,
    assetsPending: !album.length,
    photosPending: !album.length,
  }
}

export const SCHOOL_MAP = Object.fromEntries(SCHOOLS.map((s) => [s.key, s]))

// 注意：梦校没有默认值。用户没选目标学校时，首页与梦校墙引导去选，
// 不默认显示任何学校（此前默认复旦是写死的错误行为，P2 已去掉）。

// 考研初试日期（2028 考研，初试 2027-12-25）
export const EXAM_DATE = '2027-12-25'

// 只有带实景 JPG 的学校提供内置校园照片。其余院校等待上传。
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
function crest(short, color) {
  const w = 400
  const h = 400
  const font = Math.round(Math.min(w / (short.length + 1.2), h / 3.2))
  const svg =
    `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}">` +
    `<rect width="100%" height="100%" fill="${color}"/>` +
    `<text x="50%" y="52%" font-size="${font}" fill="#fff" text-anchor="middle" dominant-baseline="middle" font-family="serif">${short}</text>` +
    '</svg>'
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
  // 简称标记只能用于徽标，不进入相册。
  {
    key: 'njust',
    name: '南京理工大学',
    short: '南理工',
    city: '南京',
    logo: crest('南理工', '#5b21b6'),
    view: '',
    color: '#5b21b6',
    motto: '进德修业，志道鼎新',
    assetsPending: true,
  },
  {
    key: 'qqu',
    name: '齐齐哈尔大学',
    short: '齐大',
    city: '齐齐哈尔',
    logo: crest('齐大', '#1d4ed8'),
    view: '',
    color: '#1d4ed8',
    motto: '养正毓德，精存自生',
    assetsPending: true,
  },
  {
    key: 'csu',
    name: '中南大学',
    short: '中南',
    city: '长沙',
    logo: crest('中南', '#0369a1'),
    view: '',
    color: '#0369a1',
    motto: '知行合一，经世致用',
    assetsPending: true,
  },
  {
    key: 'seu',
    name: '东南大学',
    short: '东南',
    city: '南京',
    logo: crest('东南', '#0f766e'),
    view: '',
    color: '#0f766e',
    motto: '止于至善',
    assetsPending: true,
  },
  {
    key: 'buaa',
    name: '北京航空航天大学',
    short: '北航',
    city: '北京',
    logo: crest('北航', '#1e40af'),
    view: '',
    color: '#1e40af',
    motto: '德才兼备，知行合一',
    assetsPending: true,
  },
]

export const SCHOOL_MAP = Object.fromEntries(SCHOOLS.map((s) => [s.key, s]))

// 首页、梦校墙和管理预览共用同一份照片列表。只回退到当前学校的实景照。
export function schoolWithAlbum(row) {
  const local = SCHOOL_MAP[row.key] || {}
  const logo = row.logo_key || local.logo || ''
  const sources = Array.isArray(row.album_keys) ? row.album_keys : []
  const album = [
    ...new Set(
      sources.filter(
        (key) =>
          typeof key === 'string' &&
          key.trim() &&
          key !== logo &&
          key !== local.logo &&
          !/^data:image\/svg\+xml|\.svg(?:[?#]|$)/i.test(key),
      ),
    ),
  ]
  if (!album.length && local.view && local.view !== logo) album.push(local.view)
  return {
    color: '#526484',
    city: '',
    motto: '',
    ...local,
    ...row.info,
    key: row.key,
    name: row.name || local.name || row.key,
    short: row.short || local.short || row.name || row.key,
    logo: /^data:image\/svg\+xml/i.test(logo) ? '' : logo,
    album,
    view: album[0] || '',
    assetsPending: album.length === 0,
  }
}

// 注意：梦校没有默认值。用户没选目标学校时，首页与梦校墙引导去选，
// 不默认显示任何学校（此前默认复旦是写死的错误行为，P2 已去掉）。

// 考研初试日期（2028 考研，初试 2027-12-25）
export const EXAM_DATE = '2027-12-25'

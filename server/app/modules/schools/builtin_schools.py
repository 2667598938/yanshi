"""内置院校集中配置表（12 所）——研时改版 product-v1 第二批。

单一事实来源：seed.py（全局目录）与前端 web/src/data/schools.js 须与此表保持一致。
新增院校只改这里 + 前端素材，不要在 seed 或路由里另写一份名单。

assets_pending=True 表示该校只有名称/简称/校训/校徽，校园风景照尚未补齐：
原型 yanshi_redesign__1.html 里 5 所新校的相册图与既有 7 校的照片逐字节相同
（共只有 7 张不同照片在 12 所之间轮换），不能把别校照片冒充新校风景，
因此新校先标待定、前端用校徽纹章占位，待真实照片补齐后再把标记翻为 False。
校徽来源（原型里原样引用的官方地址，已下载存入前端 assets）：
南理工 njust.edu.cn、齐大 upload.wikimedia.org、中南 csu.edu.cn、东南 seu.edu.cn；
北航在原型里没有 logo 链接，用纹章占位。
"""

BUILTIN_SCHOOLS = [
    # key, name, short, city, motto, color, sort_order, assets_pending
    {
        "key": "tsinghua",
        "name": "清华大学",
        "short": "清华",
        "city": "北京",
        "motto": "自强不息，厚德载物",
        "color": "#7c3aed",
        "sort_order": 1,
        "assets_pending": False,
    },
    {
        "key": "pku",
        "name": "北京大学",
        "short": "北大",
        "city": "北京",
        "motto": "思想自由，兼容并包",
        "color": "#a3262e",
        "sort_order": 2,
        "assets_pending": False,
    },
    {
        "key": "nju",
        "name": "南京大学",
        "short": "南大",
        "city": "南京",
        "motto": "诚朴雄伟，励学敦行",
        "color": "#7e3ff2",
        "sort_order": 3,
        "assets_pending": False,
    },
    {
        "key": "fudan",
        "name": "复旦大学",
        "short": "复旦",
        "city": "上海",
        "motto": "博学而笃志，切问而近思",
        "color": "#0e419c",
        "sort_order": 4,
        "assets_pending": False,
    },
    {
        "key": "sjtu",
        "name": "上海交通大学",
        "short": "上交",
        "city": "上海",
        "motto": "饮水思源，爱国荣校",
        "color": "#b32222",
        "sort_order": 5,
        "assets_pending": False,
    },
    {
        "key": "ustc",
        "name": "中国科学技术大学",
        "short": "中科大",
        "city": "合肥",
        "motto": "红专并进，理实交融",
        "color": "#16407f",
        "sort_order": 6,
        "assets_pending": False,
    },
    {
        "key": "zju",
        "name": "浙江大学",
        "short": "浙大",
        "city": "杭州",
        "motto": "求是创新",
        "color": "#0058a8",
        "sort_order": 7,
        "assets_pending": False,
    },
    # 第二批新增 5 所（原型顺序）：风景照待补
    {
        "key": "njust",
        "name": "南京理工大学",
        "short": "南理工",
        "city": "南京",
        "motto": "进德修业，志道鼎新",
        "color": "#5b21b6",
        "sort_order": 8,
        "assets_pending": True,
    },
    {
        "key": "qqu",
        "name": "齐齐哈尔大学",
        "short": "齐大",
        "city": "齐齐哈尔",
        "motto": "养正毓德，精存自生",
        "color": "#1d4ed8",
        "sort_order": 9,
        "assets_pending": True,
    },
    {
        "key": "csu",
        "name": "中南大学",
        "short": "中南",
        "city": "长沙",
        "motto": "知行合一，经世致用",
        "color": "#0369a1",
        "sort_order": 10,
        "assets_pending": True,
    },
    {
        "key": "seu",
        "name": "东南大学",
        "short": "东南",
        "city": "南京",
        "motto": "止于至善",
        "color": "#0f766e",
        "sort_order": 11,
        "assets_pending": True,
    },
    {
        "key": "buaa",
        "name": "北京航空航天大学",
        "short": "北航",
        "city": "北京",
        "motto": "德才兼备，知行合一",
        "color": "#1e40af",
        "sort_order": 12,
        "assets_pending": True,
    },
]

BUILTIN_SCHOOL_KEYS = [s["key"] for s in BUILTIN_SCHOOLS]

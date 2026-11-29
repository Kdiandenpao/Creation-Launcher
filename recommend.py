"""
各分类的精选推荐（Modrinth slug + 一句中文说明）
只挑长期稳定、下载量大、对新手友好的
"""

RECOMMENDED = {
    "mod": [
        ("sodium", "帧数神器，核显也能明显提速"),
        ("fabric-api", "绝大多数 Fabric 模组的前置，必装"),
        ("lithium", "优化服务端和客户端逻辑，几乎无副作用"),
        ("iris", "光影支持（Fabric 版 OptiFine 替代）"),
        ("jei", "物品配方查询，装模组必备"),
        ("appleskin", "显示食物恢复量和饱和度"),
        ("xaeros-minimap", "小地图 + 路径点"),
        ("create", "机械动力，最有名的自动化模组"),
        ("modmenu", "模组列表界面，方便开关"),
        ("mouse-tweaks", "改背包移动、镜头灵敏度等手感"),
        ("jade", "看向方块/生物时显示信息"),
        ("rei", "REI，另一个配方查询"),
    ],
    "resourcepack": [
        ("faithful-32x", "Faithful 32x，原版风格高清材质"),
        ("fresh-animations", "生物动作增强，不换材质只加动作"),
        ("stay-true-x-better-ores-3d", "清新柔和的写实材质"),
        ("better-leaves", "树叶更自然"),
        ("low-fire", "把火焰调低，打架时不挡视线"),
        ("clear-weather", "减少雨雪粒子，帧数更稳"),
    ],
    "shader": [
        ("complementary-reimagined", "Complementary 重制版，配置要求低"),
        ("complementary-unbound", "Complementary 高配版，画面更漂亮"),
        ("bsl-shaders", "BSL，经典好看，中配可跑"),
        ("sildurs-vibrant-shaders", "Sildur's，色彩鲜艳"),
        ("makeup-ultra-fast-shaders", "超低配光影，核显也能开"),
        ("lite-shaders", "极简光影，只加氛围"),
    ],
    "datapack": [
        ("terralith", "地形生成大改，世界更好看"),
        ("tectonic", "更夸张的山脉地形"),
        ("incendium", "下界扩展，新结构新生物"),
        ("nullscape", "末地扩展"),
        ("vein-mining", "矿脉挖掘，一镐挖整条矿脉"),
        ("villager-hats", "村民帽子（纯好玩）"),
    ],
    "plugin": [
        ("essentialsx", "基础指令与管理（传送、家、经济）"),
        ("luckperms", "权限组管理，服主必备"),
        ("worldedit", "创世神，大面积编辑方块"),
        ("worldguard", "领地保护，防止拆家"),
        ("placeholderapi", "变量占位符（很多插件的前置）"),
        ("viaversion", "让高版本客户端进低版本服务器"),
        ("chunky", "预生成地图，减少卡顿"),
        ("dynmap", "网页版实时地图"),
        ("multiverse-core", "多世界管理"),
        ("vault-2.0-economy-plugins", "经济系统接口（经济插件前置）"),
    ],
    "modpack": [
        ("fabulously-optimized", "优化整合包，低配首选"),
        ("adrenaline", "激进优化，帧数拉满"),
        ("simply-optimized-reloaded", "轻量优化整合"),
        ("a-better-mc", "更好的原版体验整合包"),
        ("better-mc-fabric-bmc2", "Fabric 优化整合（第二版）"),
        ("rl-craft", "生存难度拉满的老牌整合（慎入）"),
    ],
}

TITLES = {
    "mod": "常用模组",
    "resourcepack": "热门资源包",
    "shader": "热门光影",
    "datapack": "热门数据包",
    "modpack": "热门整合包",
    "plugin": "常用插件",
}


def list_for(kind: str):
    return RECOMMENDED.get(kind, [])

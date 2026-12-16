# -*- coding: utf-8 -*-
"""
日光之湯－森林之浴 Sunlight-Builder V38 Blender 自動串接腳本（CC0 真葉片/PBR 植栽紋理）
==============================================================
用途：把工作台匯出的「Blender 場景包」（scene.json + site.glb + site.dae）
自動匯入 Blender，套程序化 PBR 材質、天空/太陽/霧/景觀燈、散佈程序化
植栽與人物、同步鏡頭與 14 鏡頭巡覽動畫，並提供 Eevee/Cycles 出圖與
iPad 相容 MP4 動畫輸出。全部操作在 3D 檢視 N 面板「日光之湯」分頁，
不需要輸入程式碼。

相容：Blender 4.x / 5.x（Eevee Next / Cycles，Apple Silicon Metal GPU），
含繁體中文等本地化介面。
V27（2026-12-15 實機回報後）：完整保留 fix1 本地化修復（bl_idname 找
節點、socket identifier 找插座、分段容錯）與 fix2 白天預覽/鳥瞰/出圖
保底/tour14 短鍵；新增 sRGB 色票換算線性色的深綠森林配色、地形依
坡度/高度分色、三個光影預設（白天清新/午後暖陽/黃昏燈火）、程序化
樹木葉片卡與 8GB 數量預算。V27 深化（同版號、面板仍 V27）：程序化
極限寫實——多層節點材質（木紋/石材/混凝土模板痕/玻璃 fresnel/雙層
波紋水面/草地多層色/土壤落葉/屋頂立邊咬合與瓦/窗框/木格柵/石牆砌縫/
鋪面濕潤，roughness+bump 連線完整）、雙層葉片卡透光與分枝竹節松針團、
森林遠近分級、池面蒸氣體積盒、三預設照片感再校、Eevee 接觸陰影與
Cycles 光路封頂。舊版試算圖灰白的主因是色值以近似線性值
直接設定（等於 sRGB 被提亮）再被 AgX 去飽和，V27 改以 sRGB 色票
定義、寫入節點前換算線性值。
授權：本腳本為專案自有程式碼；Blender 本身為 GPL 免費軟體。
fix3（2026-12-16 實機回報）：V27 匯入與材質預覽明亮，但 Eevee 試算
出圖幾乎全黑。材質預覽用工作室 HDRI、不吃場景世界/太陽/體積/合成器，
所以黑圖只可能出在渲染專屬路徑：世界體積散射與蒸氣盒在 Eevee 遮黑、
Nishita 天空節點連線/輸出節點異常、太陽方向或能量、曝光/view transform、
film/compositor/sequencer、鏡頭落在體積盒或建築內、圖層隱藏，或預設
被舊場景時間覆寫。fix3 不賭單一根因，出圖前強制保底檢查與修正（簡單
明亮天空色取代天空紋理、Eevee 試算關體積、太陽/世界/曝光下限、鏡頭
鳥瞰保底、關合成器/序列編輯器覆寫），面板列出改了什麼；渲染後亮度
過低自動以更強保底重出一次，不讓使用者拿到黑圖。
注意：本腳本以 mock bpy（含模擬繁中本地化節點名稱情境）做邏輯單元測試；
真實 Blender 驗證請依修復說明逐步確認，任何一步出錯截圖回報。
"""
import json
import math
import os
import random
import sys

try:
    import bpy
except Exception:  # 在一般 Python 環境（單元測試）時 bpy 不存在
    bpy = None

bl_info = {
    "name": "日光之湯 Sunlight-Builder 串接",
    "author": "Sunlight-Builder V38",
    "version": (31, 0, 0),
    "blender": (4, 0, 0),
    "location": "View3D > N 面板 > 日光之湯",
    "description": "匯入工作台場景包、程序化材質/植栽/人物、鏡頭巡覽與一鍵出圖",
    "category": "Import-Export",
}

# ============================================================
# 純邏輯函式（不依賴 bpy，可單元測試）
# ============================================================

# 材質分類規格：色票以 sRGB 定義（人眼挑色），寫入 Blender 節點前
# 一律換算為線性值。舊版把近似 sRGB 數值直接當線性值，渲染後被提亮
# 成灰白（草地/樹冠太淡、地形太白的主因）；AgX 又會去飽和，故色票
# 刻意選低飽和但夠深的森林綠與溫暖木石色。
def srgb_to_linear(c):
    """sRGB 單通道或 RGB tuple -> 線性值（Blender 節點顏色空間）。"""
    def one(v):
        v = min(1.0, max(0.0, float(v)))
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    if isinstance(c, (tuple, list)):
        return tuple(one(v) for v in c)
    return one(c)


def linear_to_srgb(c):
    """線性值 -> sRGB（測試/文件對照用）。"""
    def one(v):
        v = min(1.0, max(0.0, float(v)))
        return v * 12.92 if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055
    if isinstance(c, (tuple, list)):
        return tuple(one(v) for v in c)
    return one(c)


# key -> (sRGB 基底色, 粗糙度, 金屬度, 程序紋理類型, 透明度)
# V27 深化（程序化極限寫實）：每種材質在 make_material 內以多層
# 程序節點（wave/voronoi/brick/noise/fresnel/object-random）生成
# 近看紋理、roughness 變化與 bump；色票仍 sRGB 定義、寫入前換
# 線性，日式溫泉攝影感 = 低飽和暖色、深綠不洗白。
PALETTE_SRGB = {
    "timber":   ((0.37, 0.25, 0.15), 0.62, 0.0, "wood", 1.0),   # 溫暖杉木
    "wood":     ((0.45, 0.31, 0.19), 0.65, 0.0, "wood", 1.0),   # 淺暖木平台
    "lattice":  ((0.31, 0.21, 0.12), 0.58, 0.0, "lattice", 1.0),  # 木格柵深木
    "bark":     ((0.36, 0.26, 0.18), 0.92, 0.0, "bark", 1.0),   # 樹幹深棕
    "bamboo":   ((0.45, 0.58, 0.28), 0.42, 0.0, "bamboo", 1.0),  # 竹稈黃綠
    "stone":    ((0.48, 0.46, 0.42), 0.85, 0.0, "stone", 1.0),
    "rock":     ((0.42, 0.40, 0.37), 0.90, 0.0, "stone", 1.0),
    "stone_wall": ((0.50, 0.47, 0.42), 0.88, 0.0, "stonewall", 1.0),  # 砌石牆
    "concrete": ((0.44, 0.43, 0.40), 0.85, 0.0, "concrete", 1.0),
    "wall":     ((0.57, 0.51, 0.42), 0.82, 0.0, "plaster", 1.0),  # 暖米白牆
    "metal":    ((0.28, 0.30, 0.29), 0.38, 0.9, "metal", 1.0),
    "frame":    ((0.16, 0.15, 0.14), 0.35, 0.65, "frame", 1.0),  # 窗框深古銅
    "glass":    ((0.62, 0.78, 0.80), 0.06, 0.0, "glass", 0.28),
    "frosted":  ((0.82, 0.87, 0.85), 0.45, 0.0, "frosted", 0.55),
    "mirror":   ((0.85, 0.90, 0.92), 0.03, 1.0, "mirror", 1.0),
    "ceramic":  ((0.93, 0.93, 0.91), 0.25, 0.0, "ceramic", 1.0),
    "water":    ((0.12, 0.38, 0.38), 0.04, 0.0, "water", 0.80),  # 淺青清透
    "pool_bottom": ((0.13, 0.38, 0.37), 0.40, 0.0, "tile", 1.0),  # 池底青磚
    "grass":    ((0.14, 0.30, 0.12), 0.96, 0.0, "grass", 1.0),   # 深草綠
    "terrain":  ((0.15, 0.31, 0.13), 0.96, 0.0, "terrain", 1.0),
    "forest":   ((0.09, 0.22, 0.11), 0.96, 0.0, "grass", 1.0),   # 林地深綠
    "soil":     ((0.40, 0.31, 0.21), 0.97, 0.0, "soil", 1.0),   # 土壤
    "litter":   ((0.45, 0.34, 0.20), 0.97, 0.0, "soil", 1.0),   # 落葉層
    "leaf":     ((0.17, 0.36, 0.16), 0.92, 0.0, "leaf", 1.0),
    "leaf_dark": ((0.10, 0.26, 0.13), 0.93, 0.0, "leaf", 1.0),   # 針葉深綠
    "leaf_light": ((0.28, 0.46, 0.20), 0.92, 0.0, "leaf", 1.0),  # 竹/新葉
    "leaf_far": ((0.22, 0.36, 0.26), 0.95, 0.0, "leaf", 1.0),   # 遠樹霧化色
    "leaf_card": ((0.16, 0.35, 0.15), 0.90, 0.0, "leafcard", 0.96),
    "leaf_card_light": ((0.26, 0.44, 0.19), 0.90, 0.0, "leafcard", 0.96),
    "leaf_card_dark": ((0.09, 0.24, 0.12), 0.93, 0.0, "leafcard", 0.97),
    "leaf_card_far": ((0.24, 0.38, 0.28), 0.95, 0.0, "leafcard", 0.96),
    # V30 多物種葉形（紋理參數見 LEAF_TEX_PARAMS）
    "leaf_broad": ((0.15, 0.34, 0.15), 0.90, 0.0, "leaf_broad", 0.96),
    "leaf_needle": ((0.08, 0.23, 0.12), 0.94, 0.0, "leaf_needle", 0.97),
    "leaf_bamboo": ((0.24, 0.44, 0.18), 0.88, 0.0, "leaf_bamboo", 0.95),
    "leaf_fern": ((0.18, 0.42, 0.20), 0.90, 0.0, "leaf_fern", 0.94),
    "leaf_alocasia": ((0.13, 0.36, 0.18), 0.82, 0.0, "leaf_alocasia", 0.98),
    "leaf_alpinia": ((0.20, 0.42, 0.17), 0.88, 0.0, "leaf_alpinia", 0.96),
    "ornamental_grass": ((0.34, 0.44, 0.22), 0.94, 0.0, "leaf_alpinia", 0.95),
    "leaf_mid": ((0.15, 0.31, 0.17), 0.93, 0.0, "leaf_broad", 0.96),
    "moss_wet": ((0.16, 0.34, 0.18), 0.72, 0.0, "moss", 1.0),
    "stream": ((0.10, 0.34, 0.36), 0.05, 0.0, "stream", 0.82),
    "paving":   ((0.38, 0.36, 0.32), 0.62, 0.0, "paving", 1.0),  # 濕潤石板鋪面
    "tile":     ((0.54, 0.49, 0.43), 0.55, 0.0, "tile", 1.0),
    "road":     ((0.35, 0.35, 0.33), 0.92, 0.0, "asphalt", 1.0),
    "roof":     ((0.15, 0.17, 0.16), 0.62, 0.25, "roof_seam", 1.0),  # 深灰金屬立邊咬合
    "roof_tile": ((0.20, 0.22, 0.21), 0.80, 0.0, "roof_tile", 1.0),  # 深灰瓦
    "bloom":    ((0.82, 0.58, 0.62), 0.90, 0.0, "bloom", 1.0),
    "light":    ((1.00, 0.72, 0.42), 0.40, 0.0, "emission", 1.0),
    "context":  ((0.50, 0.54, 0.50), 0.95, 0.0, "context", 1.0),  # 周邊白模降對比融入霧山
    "pool_tent": ((0.55, 0.46, 0.34), 0.55, 0.0, "tent", 0.62),  # 池棚膜面+木格柵遮蔽，非水材質
    "default":  ((0.48, 0.46, 0.42), 0.80, 0.0, "concrete", 1.0),
}
# 對外規格：基底色已換算線性值（節點直接使用）
MATERIAL_SPECS = {
    k: (srgb_to_linear(c), r, m, t, a)
    for k, (c, r, m, t, a) in PALETTE_SRGB.items()
}
# V30 葉形紋理參數：vein=葉脈密度 cell=葉簇尺度 shape=卡片長寬比
# alpha=邊緣破口 trans=逆光透光；物種差異靠參數而非只換顏色
LEAF_TEX_PARAMS = {
 "leaf": dict(vein=22,cell=14,shape=(2.6,1.9),alpha=(0.05,0.62),trans=0.22),
 "leafcard": dict(vein=22,cell=14,shape=(2.6,1.9),alpha=(0.05,0.62),trans=0.22),
 "leaf_broad": dict(vein=18,cell=11,shape=(2.2,1.7),alpha=(0.04,0.58),trans=0.26),
 "leaf_needle": dict(vein=52,cell=30,shape=(4.2,1.1),alpha=(0.10,0.72),trans=0.10),
 "leaf_bamboo": dict(vein=40,cell=20,shape=(3.8,1.25),alpha=(0.08,0.68),trans=0.30),
 "leaf_fern": dict(vein=34,cell=24,shape=(3.4,1.45),alpha=(0.12,0.76),trans=0.32),
 "leaf_alocasia": dict(vein=10,cell=7,shape=(1.7,1.55),alpha=(0.02,0.50),trans=0.20),
 "leaf_alpinia": dict(vein=30,cell=16,shape=(3.5,1.3),alpha=(0.07,0.66),trans=0.28),
}
def leaf_tex_params(tex): return LEAF_TEX_PARAMS.get(tex, LEAF_TEX_PARAMS["leaf"])
# 森林三層（近/中/遠）霧化色階係數，純函式供測試
def forest_layer(distance_m):
 d=float(distance_m)
 return "near" if d<38 else ("mid" if d<78 else "far")
FOREST_LAYER_MATERIALS={"near":("leaf_broad","leaf_broad"),"mid":("leaf_mid","leaf_broad"),"far":("leaf_far","leaf_card_far")}
# 地形分色色階（sRGB）：平地草地 -> 高處林地 -> 陡坡土 -> 崖面石
TERRAIN_STOPS_SRGB = [
    (0.00, (0.15, 0.31, 0.13)),
    (0.38, (0.10, 0.24, 0.12)),
    (0.72, (0.32, 0.26, 0.18)),
    (1.00, (0.30, 0.29, 0.27)),
]

# 工作台幾何群組名稱（DAE/GLB）-> 材質分類。順序重要：先比對到的優先。
GROUP_MATERIAL_RULES = [
    ("Interior22_Mirror", "mirror"),
    ("Interior22_Ceramic", "ceramic"),
    ("Interior22_Frosted", "frosted"),
    ("Interior22_Light", "light"),
    ("Exterior22_Light", "light"),
    # 細分優先（順序重要）：窗框/格柵/石牆/瓦屋頂要在泛用規則之前
    ("WindowFrame", "frame"), ("Window_Frame", "frame"),
    ("Frames", "frame"), ("Mullion", "frame"), ("Frame", "frame"),
    ("Lattice", "lattice"), ("Screen", "lattice"),
    ("Shoji", "lattice"), ("Grille", "lattice"), ("Louver", "lattice"),
    ("StoneWall", "stone_wall"), ("Stone_Wall", "stone_wall"),
    ("Retaining_Wall", "stone_wall"), ("Retaining", "stone_wall"),
    ("RoofTile", "roof_tile"), ("Roof_Tile", "roof_tile"),
    ("TileRoof", "roof_tile"), ("Roof", "roof"),
    ("PoolBottom", "pool_bottom"), ("Pool_Bottom", "pool_bottom"),
    ("Bath_Floor", "pool_bottom"),
    ("Glass", "glass"),
    ("Windows", "glass"), ("Window", "glass"),
    ("Deck", "wood"), ("Boardwalk", "wood"),
    ("Timber", "timber"), ("Wood", "wood"), ("Bamboo", "bamboo"),
    ("Metal", "metal"),
    ("Lights", "light"), ("Lamp", "light"),
    ("Stone", "stone"), ("Rock", "rock"),
    ("Concrete", "concrete"),
    ("Waterway", "stream"), ("Stream", "stream"), ("Pond", "water"),
    ("Bath_Pools", "water"),
    ("Pool_Tent", "pool_tent"), ("Pool_Platform", "paving"),
    ("Outdoor_Pool", "water"), ("Pool", "water"),
    ("Terrain", "terrain"),
    ("Forest_Near", "leaf_far"), ("Forest_Outer", "leaf_far"),
    ("Forest", "forest"),
    ("Lawn", "grass"), ("Grass", "grass"),
    ("Soil", "soil"), ("Litter", "litter"), ("Mulch", "litter"),
    ("Roads", "road"), ("Road", "road"), ("Asphalt", "road"),
    ("Paving", "paving"), ("Pavement", "paving"), ("Court", "paving"),
    ("Pool_Platform", "paving"), ("Platform", "paving"),
    ("Floor", "tile"), ("Tile", "tile"),
    ("Lockers", "timber"),
    ("Vanities", "ceramic"),
    ("Furniture", "timber"),
    ("Showers", "ceramic"),
    ("Design_", None),  # 設計物件依尾綴材質名再判
    ("Walls", "wall"), ("Wall", "wall"),
    ("Spa", "wall"),
    ("Hall", "wall"),
    ("Lobby", "wall"),
    ("East_Block", "wall"),
    ("Context", "context"),
    ("Ramp", "paving"),
]
DESIGN_MAT_SUFFIX = {
    "wood": "wood", "rock": "rock", "metal": "metal", "tile": "tile",
    "grass": "grass", "water": "water", "glass": "glass", "bloom": "bloom",
    "leaf": "leaf", "lamp18": "light", "pink": "bloom", "gold": "bloom",
    "cream": "bloom", "red": "bloom", "purple": "bloom",
    "stone": "stone", "concrete": "concrete", "roof": "roof",
    "frame": "frame", "lattice": "lattice", "paving": "paving",
    "soil": "soil", "bamboo": "bamboo", "timber": "timber",
    "wall": "wall", "ceramic": "ceramic", "mirror": "mirror",
}
# GLB 內建材質名關鍵字（物件名判不出時備援；未知一律退 default 不爆錯）
MAT_NAME_KEYWORDS = [
    ("glass", "glass"), ("window", "glass"), ("frame", "frame"),
    ("lattice", "lattice"), ("rooftile", "roof_tile"), ("roof", "roof"),
    ("stonewall", "stone_wall"), ("stone", "stone"), ("rock", "rock"),
    ("concrete", "concrete"), ("timber", "timber"), ("wood", "wood"),
    ("bamboo", "bamboo"), ("metal", "metal"), ("water", "water"),
    ("grass", "grass"), ("leaf", "leaf"), ("soil", "soil"),
    ("paving", "paving"), ("tile", "tile"), ("ceramic", "ceramic"),
    ("mirror", "mirror"), ("wall", "wall"), ("lamp", "light"),
    ("light", "light"), ("bloom", "bloom"), ("road", "road"),
]


def material_key_for_group(name):
    """由幾何群組名稱判定材質分類 key（純函式）。"""
    n = str(name or "")
    for prefix, key in GROUP_MATERIAL_RULES:
        if prefix in n:
            if key is not None:
                return key
            tail = n.rsplit("_", 1)[-1]
            return DESIGN_MAT_SUFFIX.get(tail, "default")
    return "default"


def material_spec(key):
    return MATERIAL_SPECS.get(key, MATERIAL_SPECS["default"])


def material_key_for_names(obj_name, mat_name=""):
    """物件名優先、GLB 建材質名備援判定材質分類（純函式）。

    未知分類一律退回 "default"（混凝土感程序材質），絕不爆錯。
    """
    key = material_key_for_group(obj_name)
    if key != "default":
        return key
    m = str(mat_name or "").lower().replace("_", "").replace("-", "")
    m = m.replace("sb", "", 1) if m.startswith("sb") else m
    for kw, k in MAT_NAME_KEYWORDS:
        if kw in m:
            return k
    return "default"


def sun_position(time_minutes, manual_azimuth_deg=None):
    """
    由時刻（分鐘，0–1439）推估太陽方位角/高度角（度）。
    簡化模型：日出約 06:00、日落約 18:00（台灣緯度近似），正午高度約 68°。
    回傳 (azimuth_deg, elevation_deg, strength)。夜間 elevation 為負、strength 低。
    manual_azimuth_deg 有值時覆寫方位角（工作台手動光向）。
    """
    h = (float(time_minutes) % 1440) / 60.0
    # 太陽時角：正午 0，每小時 15 度
    hour_angle = (h - 12.0) * 15.0
    elevation = 68.0 * math.cos(math.radians(hour_angle)) - 8.0
    # 方位角：東(90) -> 南(180) -> 西(270)，以正北 0、順時針
    azimuth = 180.0 + hour_angle * 1.05
    if manual_azimuth_deg is not None:
        azimuth = float(manual_azimuth_deg)
    if elevation <= 0:
        strength = 0.12 if elevation > -12 else 0.03  # 暮光/夜間月光近似
    else:
        strength = 0.35 + 0.85 * min(1.0, elevation / 55.0)
    return (azimuth % 360.0, elevation, strength)


# 三個光影預設（面板一鍵）：同時調太陽角度/能量/顏色、世界強度、
# 曝光、景觀燈/室內暖光、霧（蒸氣氛圍）與燈具自發光。
# 黃昏預設刻意保留天空餘光（太陽高度 7 度、世界強度 0.55、曝光
# 0.65、暖燈全開），呈現淺山森林多湯的蒸氣暖燈感，不得全黑。
LIGHT_PRESETS = {
    "day": {
        "label": "白天清新（上午10點）", "timeMinutes": 600,
        "sunAzimuthDeg": 128.0, "sunElevationDeg": 48.0,
        "sunEnergy": 3.0, "sunColor": (1.0, 0.93, 0.84),
        "worldStrength": 0.50, "exposure": -0.50,
        "fogDensity": 0.00016, "fogColor": (0.75, 0.85, 0.85),
        "fogAnisotropy": 0.30, "lampEnergy": 4.0, "sunAngleDeg": 1.6,
        "steamDensity": 0.010, "steamColor": (0.92, 0.96, 0.96),
        "steamEmission": 0.0,
        "interiorEnergy": 150.0, "emissionStrength": 1.2,
        "airDensity": 1.0, "dustDensity": 0.6,
    },
    "afternoon": {
        "label": "午後暖陽（15:30）", "timeMinutes": 930,
        "sunAzimuthDeg": 235.0, "sunElevationDeg": 24.0,
        "sunEnergy": 2.9, "sunColor": (1.0, 0.80, 0.55),
        "worldStrength": 0.50, "exposure": -0.25,
        "fogDensity": 0.00016, "fogColor": (0.96, 0.84, 0.68),
        "fogAnisotropy": 0.45, "lampEnergy": 14.0, "sunAngleDeg": 1.4,
        "steamDensity": 0.018, "steamColor": (0.98, 0.92, 0.84),
        "steamEmission": 0.03,
        "interiorEnergy": 270.0, "emissionStrength": 2.4,
        "airDensity": 1.1, "dustDensity": 1.2,
    },
    "dusk": {
        "label": "黃昏燈火（17:40）", "timeMinutes": 1060,
        "sunAzimuthDeg": 262.0, "sunElevationDeg": 7.0,
        "sunEnergy": 1.6, "sunColor": (1.0, 0.55, 0.30),
        "worldStrength": 0.45, "exposure": 0.35,
        "fogDensity": 0.00034, "fogColor": (0.98, 0.72, 0.50),
        "fogAnisotropy": 0.55, "lampEnergy": 40.0, "sunAngleDeg": 2.6,
        "steamDensity": 0.055, "steamColor": (1.0, 0.82, 0.62),
        "steamEmission": 0.16,
        "interiorEnergy": 520.0, "emissionStrength": 5.0,
        "airDensity": 1.3, "dustDensity": 2.0,
    },
}
LIGHT_PRESET_ORDER = ("day", "afternoon", "dusk")
_CURRENT_PRESET = [None]  # 目前套用的預設 key（出圖保底判斷用）
# fix4：套用光影預設後標記「待保底」，render_still 出圖前自動跑
# ensure_render_safety（避免只套預設就直接 render_still 出黑圖）。
# 不在 apply 當下直接跑 ensure：那會壓掉黃昏霧/蒸氣、斷開天空紋理，
# 且低角度鏡頭（z<3）會被搬去鳥瞰並清掉巡覽動畫，改變預設本身行為。
_SAFETY_PENDING = [False]
_IN_RENDER_SAFETY = [False]


def light_preset(name):
    """取得光影預設（純函式）；未知名稱退回白天清新。"""
    return LIGHT_PRESETS.get(name, LIGHT_PRESETS["day"])


# fix2 相容別名：白天預覽 = 白天清新預設
DAY_PREVIEW = dict(LIGHT_PRESETS["day"], fogDensityMax=0.00015)


def is_dark_time(time_minutes):
    """太陽高度角 < 12 度視為黃昏/夜間（試算圖會近乎全黑）。"""
    _, el, _ = sun_position(time_minutes)
    return el < 12.0


def time_label(time_minutes):
    t = int(time_minutes) % 1440
    return "%02d:%02d" % (t // 60, t % 60)


def resolution_preset(name, preview=False):
    """解析度預設：1080p / 2K / 4K；preview 為 1/4 像素試算。"""
    table = {"1080p": (1920, 1080), "2K": (2560, 1440), "4K": (3840, 2160)}
    w, h = table.get(name, (1920, 1080))
    if preview:
        return (max(320, w // 2), max(180, h // 2))
    return (w, h)


def camera_from_pose(pose):
    """
    工作台鏡頭姿態 -> Blender 相機位置/目標/焦距（純函式）。
    pose: {center:[x,y,z], azimuthRad, elevationRad, span, camTarget:[x,y,z]|None,
           eyeHeight, fovDeg}
    V36 Y 鏡像修正：工作台鏡頭姿態（center/camTarget/cam/az）是平面
    座標（Y 向上，湯池中心 y=+19），但 GLB 幾何匯入 Blender 後
    Y 相反（湯池 y=-19，地標實測：Outdoor_Pool y -24.3..-14.1、
    Spa y -24.6..0、East_Block y -27.8..4.2）。scene.json 的
    objects/planting/forestPoints/lamps 已是 Blender 座標，不翻；
    只有鏡頭姿態在此翻 Y，az 視線方向 dy 同步取負。
    """
    center = pose.get("center") or [54, 8, 2]
    center = [float(center[0]), -float(center[1]),
              float(center[2]) if len(center) > 2 else 0.0]
    _t = pose.get("camTarget")
    target = ([float(_t[0]), -float(_t[1]),
               float(_t[2]) if len(_t) > 2 else 0.0] if _t else center)
    # tour14/customRoute 用短鍵 az/el/eye/fov/cam；current/bookmarks 用長鍵。
    # fix1 只讀長鍵，巡覽鏡頭全部落入預設值（fix2 修復）。
    az = float(pose.get("azimuthRad", pose.get("az", 1.84)))
    el = float(pose.get("elevationRad", pose.get("el", 0.36)))
    span = float(pose.get("span", 120))
    fov = float(pose.get("fovDeg", pose.get("fov", 55)))
    dist = max(6.0, span * 0.62)
    # 視線方向（由相機看向目標）：工作台 az/el 定義的近似還原
    dx = math.cos(az) * math.cos(el)
    dy = -math.sin(az) * math.cos(el)  # V36：Y 鏡像，視線 dy 取負
    dz = -math.sin(el)
    eye = float(pose.get("eyeHeight", pose.get("eye", 1.6)))
    cam = pose.get("cam")
    if cam:
        # 工作台明確站位：XY 用 cam，Z 用眼高（cam[2] 多為 0）
        loc = [float(cam[0]), -float(cam[1]),  # V36：站位 Y 翻至 Blender
               max(float(cam[2]) if len(cam) > 2 else 0.0, eye)]
        dist = math.sqrt(sum((loc[i] - target[i]) ** 2 for i in range(3)))
    else:
        loc = [target[0] - dx * dist, target[1] - dy * dist,
               max(target[2] - dz * dist, target[2] + eye * 0.4)]
    # 焦距換算：fov（垂直）-> 36mm 感光元件等效焦距近似
    focal = 18.0 / max(0.12, math.tan(math.radians(fov) / 2.0))
    focal = min(120.0, max(14.0, focal))
    return {"location": loc, "target": list(target), "focal_mm": focal,
            "distance": dist}


def tour_keyframes(shots, fps=24, loop=True):
    """
    巡覽鏡頭清單 -> keyframe 排程（純函式）。
    shots: [{name, durationSec, pose...}]，回傳 [{frame, name, camera}]。
    loop=True 時最後補回第一鏡頭姿態，達成首尾循環。
    """
    frames = []
    t = 1
    seq = list(shots)
    if loop and len(seq) > 1:
        seq = seq + [dict(seq[0], name=seq[0].get("name", "") + "（循環回）")]
    for s in seq:
        frames.append({"frame": t, "name": s.get("name", ""),
                       "camera": camera_from_pose(s)})
        t += max(1, int(round(float(s.get("durationSec", s.get("dur", 6))) * fps)))
    return {"keyframes": frames, "end_frame": t - 1, "fps": fps}


TREE_FORMS = ("broadleaf", "conifer", "pine", "bamboo", "shrub", "fern", "herb")

# 8GB 數量預算（MacBook Air M2/8GB）：森林預設上限 700 棵；葉片卡
# 物件總量另有預算，設計植栽優先給滿，森林樹在預算內分配，避免
# 700 棵 x 每棵十幾張卡片造成物件數爆量。面板可調，但有硬上限。
MAX_FOREST_DEFAULT = 700
MAX_LEAF_CARDS_PER_TREE = 18
MAX_LEAF_CARD_OBJECTS = 3500


def leaf_card_plan(design_count, forest_count, cards_per_design=12,
                   cards_per_forest=6, budget=MAX_LEAF_CARD_OBJECTS):
    """葉片卡分配計畫（純函式）：回傳 (設計樹每棵卡數, 森林樹每棵卡數,
    預估卡片物件總數)。設計植栽優先；森林卡數隨總量自動抽稀，
    總數永遠不超過 budget。"""
    design_count = max(0, int(design_count))
    forest_count = max(0, int(forest_count))
    budget = max(0, int(budget))
    per_design = min(MAX_LEAF_CARDS_PER_TREE, max(0, int(cards_per_design)))
    if design_count and per_design * design_count > budget:
        per_design = budget // design_count
    rest = budget - per_design * design_count
    per_forest = min(MAX_LEAF_CARDS_PER_TREE, max(0, int(cards_per_forest)))
    if forest_count and per_forest * forest_count > rest:
        per_forest = rest // forest_count
    total = per_design * design_count + per_forest * forest_count
    return per_design, per_forest, total


def tree_form_params(form, seed=0):
    """程序化樹型參數（純函式，seed 決定隨機變化，可重現）。

    V27 分型更明顯：闊葉多層團塊+葉片卡、針葉深綠錐層、松樹斜幹
    平台狀樹冠、竹子多稈+亮綠葉卡；樹幹加粗看得見。
    leaf/leaf2 為 sRGB 參考色，leaf_key/leaf2_key 為材質分類。
    """
    rng = random.Random(12345 + int(seed) * 7919)
    base = {
        "broadleaf": dict(trunk_h=0.42, trunk_r=0.055, canopy="blobs", blobs=9,
                          canopy_r=0.34, leaf=(0.24, 0.44, 0.22),
                          leaf_key="leaf_broad", leaf2_key="forest", cards=14),
        "conifer":   dict(trunk_h=0.30, trunk_r=0.050, canopy="cones", blobs=7,
                          canopy_r=0.24, leaf=(0.15, 0.32, 0.18),
                          leaf_key="leaf_needle", leaf2_key="forest", cards=10),
        "pine":      dict(trunk_h=0.55, trunk_r=0.045, canopy="pads", blobs=6,
                          canopy_r=0.30, leaf=(0.22, 0.40, 0.20),
                          leaf_key="leaf_needle", leaf2_key="leaf_broad", cards=12),
        "bamboo":    dict(trunk_h=0.92, trunk_r=0.018, canopy="bamboo", blobs=6,
                          canopy_r=0.16, leaf=(0.38, 0.56, 0.26),
                          leaf_key="leaf_bamboo", leaf2_key="leaf_broad", cards=18),
        "shrub":     dict(trunk_h=0.10, trunk_r=0.025, canopy="blobs", blobs=5,
                          canopy_r=0.42, leaf=(0.26, 0.46, 0.23),
                          leaf_key="leaf", leaf2_key="leaf_light", cards=10),
        "fern":      dict(trunk_h=0.02, trunk_r=0.010, canopy="fronds", blobs=11,
                          canopy_r=0.45, leaf=(0.26, 0.48, 0.24),
                          leaf_key="leaf_fern", leaf2_key="leaf_broad", cards=6),
        "herb":      dict(trunk_h=0.02, trunk_r=0.008, canopy="tuft", blobs=12,
                          canopy_r=0.40, leaf=(0.45, 0.52, 0.28),
                          leaf_key="leaf_alpinia", leaf2_key="leaf_alocasia", cards=4),
    }
    p = dict(base.get(form, base["broadleaf"]))
    p["form"] = form if form in TREE_FORMS else "broadleaf"
    # V27 深化：分枝數（主幹+分枝）、葉片卡內層比例（內暗外亮）
    p["branches"] = {"broadleaf": 4, "conifer": 0, "pine": 3,
                     "bamboo": 0, "shrub": 3, "fern": 0,
                     "herb": 0}[p["form"]]
    p["inner_card_ratio"] = 0.4
    p["cards"] = min(MAX_LEAF_CARDS_PER_TREE, p["cards"])
    p["lean"] = (rng.uniform(-0.05, 0.05), rng.uniform(-0.05, 0.05))
    p["hue_jitter"] = rng.uniform(-0.035, 0.035)
    p["scale_jitter"] = rng.uniform(0.85, 1.18)
    p["rotation"] = rng.uniform(0, math.tau)
    return p


def scatter_plan(points, max_count, seed=7):
    """
    植栽點位散佈計畫（純函式）：超過上限時均勻抽稀（保留分布），
    回傳 (選用點位清單, 是否抽稀)。points 為 dict 清單。
    """
    pts = list(points)
    if max_count <= 0 or len(pts) <= max_count:
        return pts, False
    step = len(pts) / float(max_count)
    picked = [pts[int(i * step)] for i in range(max_count)]
    return picked, True



FLOWER_COLORS = [(0.92, 0.55, 0.65), (0.62, 0.48, 0.86), (0.96, 0.90, 0.78),
                 (0.88, 0.38, 0.38), (0.95, 0.72, 0.80)]


def flower_scatter_plan(objects, seed=11, per_m2=7.0, cap=2600):
    """
    草花散佈計畫（純函式）：在花海/花台/草地區物件範圍內產生花點與草叢點。
    回傳 [{x,y,z,color,scale,kind}]，kind=flower|tuft；總量受 cap 控制。
    """
    rng = random.Random(seed)
    plan = []
    for o in objects:
        mat = o.get("mat")
        if not (mat in ("bloom", "grass") or o.get("type") in ("bed", "zone")):
            continue
        if o.get("type") == "zone" and mat not in ("bloom", "grass"):
            continue
        area = max(0.2, float(o.get("l", 2)) * float(o.get("w", 2)))
        n = int(min(420, max(6, area * per_m2)))
        ang = math.radians(float(o.get("angleDeg", 0)))
        ca, sa = math.cos(ang), math.sin(ang)
        for i in range(n):
            u = rng.uniform(-0.46, 0.46) * float(o.get("l", 2))
            v = rng.uniform(-0.46, 0.46) * float(o.get("w", 2))
            plan.append({
                "x": o["x"] + u * ca - v * sa,
                "y": o["y"] + u * sa + v * ca,
                "z": float(o.get("z", 0)) + float(o.get("h", 0.1)),
                "color": FLOWER_COLORS[rng.randrange(len(FLOWER_COLORS))],
                "scale": rng.uniform(0.05, 0.13),
                "kind": "flower" if (mat == "bloom" or i % 3) else "tuft",
            })
            if len(plan) >= cap:
                return plan
    return plan


WATER_EDGE_STYLES = ("stone", "wood", "natural")


def water_edge_plan(objects, style="stone", seed=5):
    """
    溪流/水池包邊計畫（純函式）：沿水體物件矩形邊界產生包邊元素位置。
    style: stone=石頭包邊（不規則塊石）、wood=木平台包邊（等距木板）、
    natural=自然岸（草叢＋小石疏置）。回傳 [{x,y,z,rot,scale,kind}]。
    """
    if style not in WATER_EDGE_STYLES:
        style = "stone"
    rng = random.Random(seed)
    plan = []
    for o in objects:
        if not (o.get("mat") == "water" or o.get("type") in ("stream", "pond")):
            continue
        # V26：逐物件包邊（edge26）優先於全域 style；none 表示不包邊
        ostyle = o.get("edge26") or style
        if ostyle == "none":
            continue
        if ostyle not in WATER_EDGE_STYLES:
            ostyle = "stone"
        l, w = float(o.get("l", 4)), float(o.get("w", 2))
        ang = math.radians(float(o.get("angleDeg", 0)))
        ca, sa = math.cos(ang), math.sin(ang)
        z = float(o.get("z", 0)) + float(o.get("h", 0.1))
        # 沿矩形周邊取點（溪流以長邊為主）
        per = []
        step = 0.55 if ostyle == "stone" else 0.42 if ostyle == "wood" else 0.8
        nx = max(2, int(l / step))
        ny = max(1, int(w / step))
        for i in range(nx + 1):
            u = -l / 2 + l * i / nx
            per.append((u, -w / 2)); per.append((u, w / 2))
        if o.get("type") != "stream":
            for i in range(1, ny):
                v = -w / 2 + w * i / ny
                per.append((-l / 2, v)); per.append((l / 2, v))
        for (u, v) in per:
            jitter = 0.10 if ostyle != "wood" else 0.015
            uu = u + rng.uniform(-jitter, jitter)
            vv = v + rng.uniform(-jitter, jitter)
            plan.append({
                "x": o["x"] + uu * ca - vv * sa,
                "y": o["y"] + uu * sa + vv * ca,
                "z": z,
                "rot": ang + (rng.uniform(-0.5, 0.5) if ostyle == "stone" else 0.0),
                "scale": rng.uniform(0.22, 0.5) if ostyle == "stone"
                         else 0.4 if ostyle == "wood" else rng.uniform(0.12, 0.3),
                "kind": ostyle,
            })
    return plan


def steam_plan(objects, cap=12):
    """池面蒸氣盒計畫（純函式）：水體物件上方低密度體積盒。

    回傳 [{x,y,z,l,w,h,angleDeg}]，總量受 cap 控制（8GB 體積成本）。
    """
    plan = []
    for o in objects:
        if not (o.get("mat") == "water"
                or o.get("type") in ("stream", "pond", "pool")):
            continue
        l = max(1.0, float(o.get("l", 4)))
        w = max(1.0, float(o.get("w", 2)))
        plan.append({
            "x": float(o.get("x", 0)), "y": float(o.get("y", 0)),
            "z": float(o.get("z", 0)) + float(o.get("h", 0.1)) + 0.45,
            "l": l * 0.92, "w": w * 0.92, "h": 0.9,
            "angleDeg": float(o.get("angleDeg", 0)),
        })
        if len(plan) >= cap:
            break
    return plan


def interior_furniture_plan():
    """
    餐廳/大廳/宴會廳家具計畫（純函式，座標依既有建築量體推估，可在
    Blender 內整組移動/替換）：回傳 [{kind,x,y,z,rot,scale}]。
    大廳約 X52–77、宴會廳 X36–79、餐廳 X88–110（工作台座標）。
    """
    plan = []
    # 迎賓大廳：接待櫃檯 + 沙發組 + 茶几 + 盆栽
    plan.append(dict(kind="counter", x=64.5, y=-2.0, z=3.5, rot=0, scale=1.0))
    for i, (x, y, r) in enumerate([(58, 3.5, 0), (58, 6.5, 3.14), (71, 3.5, 0),
                                    (71, 6.5, 3.14)]):
        plan.append(dict(kind="sofa", x=x, y=y, z=3.5, rot=r, scale=1.0))
    for x in (58, 71):
        plan.append(dict(kind="table_low", x=x, y=5.0, z=3.5, rot=0, scale=1.0))
    for x in (54.5, 75.5):
        plan.append(dict(kind="planter", x=x, y=7.5, z=3.5, rot=0, scale=1.0))
    # 宴會廳：圓桌組
    for gx in (44, 54, 64, 74):
        for gy in (-2, 3):
            plan.append(dict(kind="round_table", x=gx, y=gy, z=3.5, rot=0, scale=1.0))
    # 餐廳：方桌椅組（落地窗側留走道）
    for gx in (93, 98, 103, 108):
        for gy in (-20, -14, -8, -2):
            plan.append(dict(kind="dining_set", x=gx, y=gy, z=0.15,
                             rot=0.0 if gx % 2 else 1.57, scale=1.0))
    return plan



def pet_facility_plan():
    """
    寵物友善設計要素（純函式，V25 僅預留清單與分區原則，不擅自配置）：
    現代年輕客群可帶寵物；與裸湯/池水區明確分區，V26 工作台新增
    「寵物設施」物件類別後再由設計者放置。
    """
    return {
        "concept": "寵物友善（可帶寵物入園，裸湯/池水區除外）",
        "elements": [
            {"kind": "pet_lawn", "name": "寵物活動草坪", "note": "圍欄/綠籬界定、耐踐踏草種、遮蔭喬木"},
            {"kind": "water_point", "name": "寵物飲水點", "note": "低矮飲水槽、近步道節點、排水"},
            {"kind": "waste_station", "name": "拾便袋站", "note": "袋箱+垃圾桶，步道入口與草坪邊"},
            {"kind": "leash_path", "name": "牽繩步道", "note": "環園步道標示牽繩區，寬度容人狗並行"},
            {"kind": "shade_rest", "name": "遮蔭休憩", "note": "座椅+繫繩柱+遮蔭，鄰近草坪"},
            {"kind": "pet_safe_planting", "name": "寵物安全植栽", "note": "避開對犬貓有毒植物（如夾竹桃、百合、杜鵑誤食風險區隔）"},
        ],
        "zoning": [
            "裸湯區、室內湯池、中央 SPA 池：寵物禁止進入，入口設明確標示與門禁",
            "戶外泳池池畔：寵物不下水，僅牽繩通行或劃設觀景休憩帶",
            "餐廳/大廳：依業者政策，預留戶外寵物友善座位區",
            "寵物草坪與兒童戲水/花海區以綠籬或高差分區，避免衝突",
        ],
        "status": "V26 工作台已可放置寵物設施物件（petlawn/petwater/petwaste/petshade/petwash/petsign），幾何隨 GLB 匯入；未放置時僅保留分區原則",
    }


PET_TYPES26 = ("petlawn", "petwater", "petwaste", "petshade", "petwash", "petsign")


def pet_placed_plan(objects):
    """V26 已放置寵物設施清單（純函式）：由 scene.json objects 篩選。"""
    return [dict(kind=o.get("type"), id=o.get("id"), x=o.get("x"), y=o.get("y"),
                 z=o.get("z"), l=o.get("l"), w=o.get("w"), h=o.get("h"))
            for o in objects if o.get("type") in PET_TYPES26]


def load_scene_package(path):
    """讀取 scene.json（path 可為檔案或資料夾），回傳 (scene dict, 資料夾)。"""
    if os.path.isdir(path):
        folder = path
        scene_path = os.path.join(path, "scene.json")
    else:
        folder = os.path.dirname(os.path.abspath(path))
        scene_path = path
    with open(scene_path, "r", encoding="utf-8") as f:
        scene = json.load(f)
    if scene.get("format") not in ("SunlightScene25", "SunlightScene26",
                                   "SunlightScene27"):
        raise ValueError("不是 SunlightScene25/26/27 場景包：" + str(scene.get("format")))
    return scene, folder


# ============================================================
# Blender 內部實作（需要 bpy）
# ============================================================

def _collection(name):
    if bpy is None:
        return None
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(col)
    return col


def _link(obj, collection=None):
    if collection is not None:
        for c in list(obj.users_collection):
            c.objects.unlink(obj)
        collection.objects.link(obj)
    return obj


# ============================================================
# 語言無關節點存取（fix1）
# 繁中/本地化介面下，節點名稱與 socket 名稱會被翻譯（例如
# 「Principled BSDF」變成「原理化 BSDF」），以英文名稱查找會回傳
# None 或 KeyError。以下 helper 一律以 bl_idname 找節點、以 socket
# identifier（語言無關）找插座；identifier 找不到時才退回名稱，
# 最後才用已知索引。找不到時回傳可吸收設定的空插座並記錄警告，
# 絕不讓單一插座缺失中斷整個匯入。
# ============================================================

_WARNINGS = []


def _warn(msg):
    _WARNINGS.append(str(msg))
    print("[日光之湯][警告] " + str(msg))


class _NullSocket:
    """找不到插座時的替身：吸收 default_value 設定與 driver 呼叫。"""
    is_null_socket = True

    def __init__(self, identifier=""):
        self.identifier = identifier
        self.name = identifier
        self._value = None

    @property
    def default_value(self):
        return self._value

    @default_value.setter
    def default_value(self, value):
        self._value = value

    def driver_add(self, *args, **kwargs):
        raise RuntimeError("插座不存在，略過 driver：" + self.identifier)


# 已知 socket 索引（Blender 4.x/5.x 順序；僅作 identifier 與名稱都
# 找不到時的最後備援，正常情況不會用到）
_SOCKET_INDEX = {
    ("ShaderNodeBsdfPrincipled", "in", "Base Color"): 0,
    ("ShaderNodeBsdfPrincipled", "in", "Metallic"): 1,
    ("ShaderNodeBsdfPrincipled", "in", "Roughness"): 2,
    ("ShaderNodeBsdfPrincipled", "in", "IOR"): 3,
    ("ShaderNodeBsdfPrincipled", "in", "Alpha"): 4,
    ("ShaderNodeBsdfPrincipled", "in", "Normal"): 5,
    ("ShaderNodeBsdfPrincipled", "in", "Subsurface Weight"): 8,
    ("ShaderNodeBsdfPrincipled", "in", "Subsurface Radius"): 9,
    ("ShaderNodeBsdfPrincipled", "in", "Transmission Weight"): 18,
    ("ShaderNodeBsdfPrincipled", "in", "Emission Color"): 27,
    ("ShaderNodeBsdfPrincipled", "in", "Emission Strength"): 28,
    ("ShaderNodeBsdfPrincipled", "out", "BSDF"): 0,
    ("ShaderNodeOutputMaterial", "in", "Surface"): 0,
    ("ShaderNodeOutputMaterial", "in", "Volume"): 1,
    ("ShaderNodeOutputWorld", "in", "Surface"): 0,
    ("ShaderNodeOutputWorld", "in", "Volume"): 1,
    ("ShaderNodeBackground", "in", "Color"): 0,
    ("ShaderNodeBackground", "in", "Strength"): 1,
    ("ShaderNodeBackground", "out", "Background"): 0,
    ("ShaderNodeTexSky", "out", "Color"): 0,
    ("ShaderNodeVolumeScatter", "in", "Color"): 0,
    ("ShaderNodeVolumeScatter", "in", "Density"): 1,
    ("ShaderNodeVolumeScatter", "in", "Anisotropy"): 2,
    ("ShaderNodeVolumeScatter", "out", "Volume"): 0,
    ("ShaderNodeTexCoord", "out", "Generated"): 0,
    ("ShaderNodeTexCoord", "out", "Normal"): 1,
    ("ShaderNodeTexCoord", "out", "UV"): 2,
    ("ShaderNodeTexCoord", "out", "Object"): 3,
    ("ShaderNodeMapping", "in", "Vector"): 0,
    ("ShaderNodeMapping", "in", "Scale"): 3,
    ("ShaderNodeMapping", "out", "Vector"): 0,
    ("ShaderNodeValToRGB", "in", "Fac"): 0,
    ("ShaderNodeValToRGB", "out", "Color"): 0,
    ("ShaderNodeBump", "in", "Strength"): 0,
    ("ShaderNodeBump", "in", "Distance"): 1,
    ("ShaderNodeBump", "in", "Height"): 2,
    ("ShaderNodeBump", "in", "Normal"): 3,
    ("ShaderNodeBump", "out", "Normal"): 0,
    ("ShaderNodeTexWave", "in", "Vector"): 0,
    ("ShaderNodeTexWave", "in", "Scale"): 1,
    ("ShaderNodeTexWave", "in", "Distortion"): 2,
    ("ShaderNodeTexWave", "in", "Detail"): 3,
    ("ShaderNodeTexWave", "out", "Color"): 0,
    ("ShaderNodeTexWave", "out", "Fac"): 1,
    ("ShaderNodeTexVoronoi", "in", "Vector"): 0,
    ("ShaderNodeTexVoronoi", "in", "Scale"): 2,
    ("ShaderNodeTexVoronoi", "in", "Randomness"): 8,
    ("ShaderNodeTexVoronoi", "out", "Distance"): 0,
    ("ShaderNodeTexNoise", "in", "Vector"): 0,
    ("ShaderNodeTexNoise", "in", "W"): 1,
    ("ShaderNodeTexNoise", "in", "Scale"): 2,
    ("ShaderNodeTexNoise", "in", "Detail"): 3,
    ("ShaderNodeTexNoise", "out", "Fac"): 0,
    ("ShaderNodeTexNoise", "out", "Color"): 1,
    ("ShaderNodeNewGeometry", "out", "Position"): 0,
    ("ShaderNodeNewGeometry", "out", "Normal"): 1,
    ("ShaderNodeSeparateXYZ", "in", "Vector"): 0,
    ("ShaderNodeSeparateXYZ", "out", "X"): 0,
    ("ShaderNodeSeparateXYZ", "out", "Y"): 1,
    ("ShaderNodeSeparateXYZ", "out", "Z"): 2,
    ("ShaderNodeMath", "in", "Value"): 0,
    ("ShaderNodeMath", "out", "Value"): 0,
    ("ShaderNodeMapRange", "in", "Value"): 0,
    ("ShaderNodeMapRange", "in", "From Min"): 1,
    ("ShaderNodeMapRange", "in", "From Max"): 2,
    ("ShaderNodeMapRange", "in", "To Min"): 3,
    ("ShaderNodeMapRange", "in", "To Max"): 4,
    ("ShaderNodeMapRange", "out", "Result"): 0,
    ("ShaderNodeBsdfPrincipled", "in", "Specular IOR Level"): 13,
    ("ShaderNodeBsdfPrincipled", "in", "Coat Weight"): 19,
    ("ShaderNodeBsdfPrincipled", "in", "Coat Roughness"): 20,
    ("ShaderNodeBsdfPrincipled", "in", "Sheen Weight"): 24,
    ("ShaderNodeBsdfPrincipled", "in", "Sheen Color"): 25,
    ("ShaderNodeMixRGB", "in", "Fac"): 0,
    ("ShaderNodeMixRGB", "in", "Color1"): 1,
    ("ShaderNodeMixRGB", "in", "Color2"): 2,
    ("ShaderNodeMixRGB", "out", "Color"): 0,
    ("ShaderNodeTexBrick", "in", "Vector"): 0,
    ("ShaderNodeTexBrick", "in", "Color1"): 1,
    ("ShaderNodeTexBrick", "in", "Color2"): 2,
    ("ShaderNodeTexBrick", "in", "Mortar"): 3,
    ("ShaderNodeTexBrick", "in", "Scale"): 4,
    ("ShaderNodeTexBrick", "in", "Mortar Size"): 5,
    ("ShaderNodeTexBrick", "in", "Bias"): 7,
    ("ShaderNodeTexBrick", "in", "Brick Width"): 8,
    ("ShaderNodeTexBrick", "in", "Row Height"): 9,
    ("ShaderNodeTexBrick", "out", "Color"): 0,
    ("ShaderNodeTexBrick", "out", "Fac"): 1,
    ("ShaderNodeFresnel", "in", "IOR"): 0,
    ("ShaderNodeFresnel", "out", "Fac"): 0,
    ("ShaderNodeObjectInfo", "out", "Random"): 4,
    ("ShaderNodeTexNoise", "in", "Roughness"): 4,
    ("ShaderNodeTexNoise", "in", "Distortion"): 6,
    ("ShaderNodeTexWave", "in", "Detail Scale"): 4,
    ("ShaderNodeTexWave", "in", "Detail Roughness"): 5,
    ("ShaderNodeTexVoronoi", "out", "Color"): 1,
    ("ShaderNodeNewGeometry", "out", "Pointiness"): 6,
    ("ShaderNodeVolumePrincipled", "in", "Color"): 0,
    ("ShaderNodeVolumePrincipled", "in", "Density"): 1,
    ("ShaderNodeVolumePrincipled", "in", "Anisotropy"): 3,
    ("ShaderNodeVolumePrincipled", "in", "Emission Strength"): 5,
    ("ShaderNodeVolumePrincipled", "in", "Emission Color"): 6,
    ("ShaderNodeVolumePrincipled", "out", "Volume"): 0,
    ("ShaderNodeBsdfTranslucent", "in", "Color"): 0,
    ("ShaderNodeBsdfTranslucent", "in", "Normal"): 1,
    ("ShaderNodeBsdfTranslucent", "out", "BSDF"): 0,
    ("ShaderNodeMixShader", "in", "Fac"): 0,
    ("ShaderNodeMixShader", "out", "Shader"): 0,
}


def _find_node(node_tree, bl_idname):
    """以 bl_idname（語言無關）找節點；找不到回傳 None。"""
    if node_tree is None:
        return None
    for node in node_tree.nodes:
        if getattr(node, "bl_idname", None) == bl_idname:
            return node
    return None


def _sock(node, direction, identifier):
    """找 socket：identifier 優先 → 名稱備援 → 已知索引最後備援。

    direction 為 "in" 或 "out"。找不到回傳 _NullSocket（不拋錯）。
    """
    if node is None:
        _warn("節點不存在，略過插座 " + identifier)
        return _NullSocket(identifier)
    sockets = node.inputs if direction == "in" else node.outputs
    for sock in sockets:
        if getattr(sock, "identifier", None) == identifier:
            return sock
    try:
        sock = sockets[identifier]
        if sock is not None:
            return sock
    except Exception:
        pass
    idx = _SOCKET_INDEX.get((getattr(node, "bl_idname", ""), direction,
                             identifier))
    if idx is not None:
        try:
            if idx < len(sockets):
                return sockets[idx]
        except Exception:
            pass
    _warn("找不到插座 %s（節點 %s），略過此設定"
          % (identifier, getattr(node, "bl_idname", "?")))
    return _NullSocket(identifier)


def _in(node, identifier):
    return _sock(node, "in", identifier)


def _out(node, identifier):
    return _sock(node, "out", identifier)


def _sock_index(node, direction, index):
    """以索引取 socket（Math 節點多個 Value 輸入 identifier 相近時用）。"""
    if node is None:
        return _NullSocket("index%d" % index)
    sockets = node.inputs if direction == "in" else node.outputs
    try:
        if 0 <= index < len(sockets):
            return sockets[index]
    except Exception:
        pass
    _warn("socket 索引 %d 不存在（節點 %s），略過"
          % (index, getattr(node, "bl_idname", "?")))
    return _NullSocket("index%d" % index)


def _link_sockets(node_tree, from_sock, to_sock):
    """安全連線：任一端為空插座就跳過並記錄，不中斷流程。"""
    if (from_sock is None or to_sock is None
            or getattr(from_sock, "is_null_socket", False)
            or getattr(to_sock, "is_null_socket", False)):
        _warn("連線略過（插座不存在）：%s -> %s"
              % (getattr(from_sock, "identifier", "?"),
                 getattr(to_sock, "identifier", "?")))
        return False
    try:
        node_tree.links.new(from_sock, to_sock)
        return True
    except Exception as e:
        _warn("連線失敗 %s -> %s：%s"
              % (getattr(from_sock, "identifier", "?"),
                 getattr(to_sock, "identifier", "?"), e))
        return False


def _principled(node_tree):
    """取得 Principled BSDF 節點（語言無關）；不存在就建立並接上輸出。"""
    bsdf = _find_node(node_tree, "ShaderNodeBsdfPrincipled")
    if bsdf is None:
        bsdf = node_tree.nodes.new("ShaderNodeBsdfPrincipled")
        _warn("材質缺少 Principled BSDF 節點，已自動建立")
    out = _find_node(node_tree, "ShaderNodeOutputMaterial")
    if out is None:
        out = node_tree.nodes.new("ShaderNodeOutputMaterial")
        _warn("材質缺少材質輸出節點，已自動建立")
    # 確保 BSDF 有接到輸出 Surface（已被其他連線佔用時不強搶）
    surface = _in(out, "Surface")
    if not getattr(surface, "is_null_socket", False) \
            and not getattr(surface, "is_linked", False):
        _link_sockets(node_tree, _out(bsdf, "BSDF"), surface)
    return bsdf


def _set_enum(obj, prop, candidates):
    """語言無關地設定 enum 屬性：先查可用 identifier 清單再挑。

    candidates 為偏好順序的 identifier 清單；全部不可用時保留原值
    並記錄警告（不拋錯）。回傳實際設定的值或 None。
    """
    # fix4：動態 enum（如 render.engine 的 CYCLES、compute_device_type）
    # 不在靜態 enum_items 清單內，先查清單會誤判不可用而跳過（VM 實測
    # 誤判「找不到 Cycles」退回 Eevee）。改為直接試賦值，失敗才換下一個。
    for cand in candidates:
        try:
            setattr(obj, prop, cand)
            return cand
        except Exception:
            continue
    _warn("enum %s 無可用選項 %s，保留原設定" % (prop, candidates))
    return None


def _shade(color, factor):
    """線性色乘係數（夾在 0..1）。"""
    return tuple(min(1.0, max(0.0, c * factor)) for c in color)


def _mix_srgb(a, b, t):
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


# ===== V37 CC0 真貼圖（Poly Haven CC0，使用者 2026-12-16 同意下載）=====
# 資產搜尋：環境變數 SB_CC0_DIR > 腳本/場景包旁 assets-cc0/ >
# .blend 旁 assets-cc0/ > ~/workspace/sunlight-builder/assets-cc0。
# 找不到資產時自動退回程序化材質，絕不爆錯。授權清單見資產包
# CC0-授權清單.md（Poly Haven 全站 CC0，可商用免標示）。
CC0_PBR = {  # key: (diffuse, normal_gl, rough, 平鋪公尺, 色調乘數sRGB)
 "grass": ("leafy_grass_Diffuse_2k.jpg","leafy_grass_nor_gl_2k.jpg","leafy_grass_Rough_2k.jpg",3.0,(0.40,0.64,0.38)),
 "terrain": ("leafy_grass_Diffuse_2k.jpg","leafy_grass_nor_gl_2k.jpg","leafy_grass_Rough_2k.jpg",4.0,(0.36,0.58,0.36)),
 "forest": ("forest_leaves_03_Diffuse_2k.jpg","forest_leaves_03_nor_gl_2k.jpg","forest_leaves_03_Rough_2k.jpg",3.0,(0.55,0.78,0.50)),
 "litter": ("forest_leaves_03_Diffuse_2k.jpg","forest_leaves_03_nor_gl_2k.jpg","forest_leaves_03_Rough_2k.jpg",2.5,(0.85,0.80,0.62)),
 "stone_wall": ("japanese_stone_wall_Diffuse_2k.jpg","japanese_stone_wall_nor_gl_2k.jpg","japanese_stone_wall_Rough_2k.jpg",2.2,(0.74,0.72,0.66)),
 "stone": ("mossy_rock_Diffuse_2k.jpg","mossy_rock_nor_gl_2k.jpg","mossy_rock_Rough_2k.jpg",1.6,(0.85,0.88,0.80)),
 "rock": ("mossy_rock_Diffuse_2k.jpg","mossy_rock_nor_gl_2k.jpg","mossy_rock_Rough_2k.jpg",2.0,(0.80,0.85,0.78)),
 "bark": ("bark_brown_01_Diffuse_2k.jpg","bark_brown_01_nor_gl_2k.jpg","bark_brown_01_Rough_2k.jpg",1.2,(0.80,0.72,0.62)),
 "wood": ("brown_planks_05_Diffuse_2k.jpg","brown_planks_05_nor_gl_2k.jpg","brown_planks_05_Rough_2k.jpg",3.5,(0.68,0.54,0.42)),
 "timber": ("brown_planks_05_Diffuse_2k.jpg","brown_planks_05_nor_gl_2k.jpg","brown_planks_05_Rough_2k.jpg",3.0,(0.52,0.40,0.30)),
 "soil": ("grass_ground_Diffuse_2k.jpg","grass_ground_nor_gl_2k.jpg","grass_ground_Rough_2k.jpg",3.0,(0.80,0.74,0.60)),
}
CC0_LEAF_CLUSTER = {  # 葉片卡：真葉片 alpha 葉簇（CC0 葉片合成）
 "leaf_card": "leaf_cluster_broad_1k.png",
 "leaf_card_light": "leaf_cluster_light_1k.png",
 "leaf_card_dark": "leaf_cluster_dark_1k.png",
 "leaf_card_far": "leaf_cluster_broad_1k.png",
 "leaf_broad": "leaf_cluster_broad_1k.png",
 "leaf_mid": "leaf_cluster_broad_1k.png",
 "leaf_fern": "leaf_cluster_fern_1k.png",
 "leaf_bamboo": "leaf_cluster_fern2_1k.png",
 "leaf_alpinia": "leaf_cluster_fern2_1k.png",
 "ornamental_grass": "leaf_cluster_fern2_1k.png",
 "leaf_needle": "leaf_cluster_dark_1k.png",
 "leaf_alocasia": "leaf_cluster_light_1k.png",
}
CC0_CANOPY = {  # 樹冠團塊：落葉真紋理染色，消程序化平滑感
 "leaf": (0.42,0.72,0.40), "leaf_dark": (0.30,0.58,0.34),
 "leaf_light": (0.55,0.85,0.45), "leaf_far": (0.52,0.72,0.55),
}
_CC0_DIR_CACHE = []
def cc0_dir():
    if _CC0_DIR_CACHE:
        return _CC0_DIR_CACHE[0]
    cands = []
    env = os.environ.get("SB_CC0_DIR")
    if env:
        cands.append(env)
        # 明確指定時只用該路徑（測試可指向不存在路徑關閉 CC0）
        for c in cands:
            if os.path.isfile(os.path.join(c, "leaf_cluster_broad_1k.png")):
                _CC0_DIR_CACHE.append(c); return c
        _CC0_DIR_CACHE.append(None); return None
    try:
        here = os.path.dirname(os.path.abspath(__file__))
        cands += [os.path.join(here, "assets-cc0"),
                  os.path.join(os.path.dirname(here), "assets-cc0")]
    except Exception:
        pass
    try:
        if bpy.data.filepath:
            bd = os.path.dirname(bpy.data.filepath)
            cands += [os.path.join(bd, "assets-cc0"),
                      os.path.join(os.path.dirname(bd), "assets-cc0")]
    except Exception:
        pass
    cands.append(os.path.expanduser("~/workspace/sunlight-builder/assets-cc0"))
    found = None
    for c in cands:
        if c and os.path.isfile(os.path.join(c, "leaf_cluster_broad_1k.png")):
            found = c; break
    _CC0_DIR_CACHE.append(found)
    if found:
        _warn("V37 CC0 資產：" + found)
    return found

def _cc0_image(fname, non_color=False):
    d = cc0_dir()
    if not d:
        return None
    path = os.path.join(d, fname)
    if not os.path.isfile(path):
        return None
    try:
        img = bpy.data.images.get(fname)
    except Exception:
        return None
    if img is None:
        try:
            img = bpy.data.images.load(path)
        except Exception:
            return None
    if non_color:
        try:
            img.colorspace_settings.name = "Non-Color"
        except Exception:
            pass
    return img

def _cc0_apply(mat, key):
    """有 CC0 資產時以真貼圖覆寫材質節點；回傳 True 表示已套用。"""
    try:
        if cc0_dir() is None:
            return False
    except Exception:
        return False
    if key not in CC0_PBR and key not in CC0_LEAF_CLUSTER and key not in CC0_CANOPY:
        return False
    nt = mat.node_tree
    bsdf = _principled(nt)
    coord = nt.nodes.new("ShaderNodeTexCoord"); coord.location = (-1400, 300)
    mapping = nt.nodes.new("ShaderNodeMapping"); mapping.location = (-1200, 300)
    _link_sockets(nt, _out(coord, "Object"), _in(mapping, "Vector"))
    def tex_node(fname, non_color=False, uv=False):
        img = _cc0_image(fname, non_color)
        if img is None:
            return None
        n = nt.nodes.new("ShaderNodeTexImage")
        n.image = img
        try:
            n.projection = "FLAT" if uv else "BOX"
            n.projection_blend = 0.25
        except Exception:
            pass
        _link_sockets(nt, _out(coord, "UV") if uv else _out(mapping, "Vector"),
                      _in(n, "Vector"))
        return n
    def tint_mul(sock, tint):
        mix = nt.nodes.new("ShaderNodeMix")
        try:
            mix.data_type = "RGBA"; mix.blend_type = "MULTIPLY"
        except Exception:
            pass
        _in(mix, "Factor").default_value = 1.0
        _link_sockets(nt, sock, _sock_index(mix, "in", 6))
        _sock_index(mix, "in", 7).default_value = (*srgb_to_linear(tint), 1.0)
        return _sock_index(mix, "out", 2)
    if key in CC0_LEAF_CLUSTER:
        n = tex_node(CC0_LEAF_CLUSTER[key], uv=True)
        if n is None:
            return False
        _link_sockets(nt, _out(n, "Color"), _in(bsdf, "Base Color"))
        _link_sockets(nt, _out(n, "Alpha"), _in(bsdf, "Alpha"))
        _in(bsdf, "Roughness").default_value = 0.9
        try:
            _in(bsdf, "Subsurface Weight").default_value = 0.35
        except Exception:
            pass
        trans = nt.nodes.new("ShaderNodeBsdfTranslucent")
        _link_sockets(nt, _out(n, "Color"), _in(trans, "Color"))
        mixsh = nt.nodes.new("ShaderNodeMixShader")
        _in(mixsh, "Fac").default_value = 0.22
        _link_sockets(nt, _out(bsdf, "BSDF"), _sock_index(mixsh, "in", 1))
        _link_sockets(nt, _out(trans, "BSDF"), _sock_index(mixsh, "in", 2))
        out = _find_node(nt, "ShaderNodeOutputMaterial")
        if out is not None:
            _link_sockets(nt, _out(mixsh, "Shader"), _in(out, "Surface"))
        return True
    if key in CC0_CANOPY:
        _in(mapping, "Scale").default_value = (0.55, 0.55, 0.55)
        n = tex_node("forest_leaves_03_Diffuse_2k.jpg")
        if n is None:
            return False
        _link_sockets(nt, tint_mul(_out(n, "Color"), CC0_CANOPY[key]),
                      _in(bsdf, "Base Color"))
        bump = nt.nodes.new("ShaderNodeBump")
        _in(bump, "Strength").default_value = 0.6
        _in(bump, "Distance").default_value = 0.05
        _link_sockets(nt, _out(n, "Color"), _in(bump, "Height"))
        _link_sockets(nt, _out(bump, "Normal"), _in(bsdf, "Normal"))
        _in(bsdf, "Roughness").default_value = 0.95
        return True
    diff, nor, rough_f, tile_m, tint = CC0_PBR[key]
    sc = 1.0 / max(0.2, tile_m)
    _in(mapping, "Scale").default_value = (sc, sc, sc)
    nd = tex_node(diff)
    if nd is None:
        return False
    _link_sockets(nt, tint_mul(_out(nd, "Color"), tint), _in(bsdf, "Base Color"))
    nr = tex_node(rough_f, non_color=True)
    if nr is not None:
        _link_sockets(nt, _out(nr, "Color"), _in(bsdf, "Roughness"))
    nn = tex_node(nor, non_color=True)
    if nn is not None:
        nm = nt.nodes.new("ShaderNodeNormalMap")
        _in(nm, "Strength").default_value = 0.85
        _link_sockets(nt, _out(nn, "Color"), _in(nm, "Color"))
        _link_sockets(nt, _out(nm, "Normal"), _in(bsdf, "Normal"))
    return True


def make_material(key):
    """程序化 PBR 材質（多層節點生成，不依賴外部貼圖）。

    V27 深化（程序化極限寫實）：每種材質以 wave/voronoi/brick/
    noise/fresnel/object-random 多層節點生成近看紋理，roughness
    與 bump/normal 皆有連線變化（非單一常數）；色票 sRGB 定義、
    寫入前換線性，日式溫泉攝影感（低飽和暖、深綠不洗白）。
    舊版 SB_ 材質以 sb_version+sb_detail 辨識並自動重建。
    全部以 bl_idname + socket identifier 存取，語言無關（fix1）。
    """
    if key not in MATERIAL_SPECS:
        key = "default"
    name = "SB_" + key
    mat = bpy.data.materials.get(name)
    if mat is not None:
        try:
            if mat.get("sb_complete") and mat.get("sb_version") == 38 \
                    and (mat.get("sb_detail") or 0) >= 7:
                return mat
        except Exception:
            return mat
        _warn("材質 %s 為舊版/未完成版本，重新建立（V30 寫實色票）" % name)
        try:
            if mat.node_tree is not None:
                mat.node_tree.nodes.clear()
        except Exception:
            pass
    color, rough, metal, tex, alpha = material_spec(key)
    srgb = PALETTE_SRGB[key][0]
    if mat is None:
        mat = bpy.data.materials.new(name)
    try:
        mat.diffuse_color = (*color, alpha)  # 材質預覽色（線性）
    except Exception:
        pass
    mat.use_nodes = True
    # 葉片卡/蕨葉平面需雙面顯示；其餘材質維持預設背面剔除省效能
    try:
        mat.use_backface_culling = tex not in LEAF_TEX_PARAMS
    except Exception:
        pass
    if alpha < 1.0:
        # 葉片卡用 DITHERED 避免透明排序問題；玻璃/水用 BLENDED
        method = "DITHERED" if tex in LEAF_TEX_PARAMS else "BLENDED"
        try:
            mat.surface_render_method = method  # Blender 4.2+
        except Exception:
            try:
                mat.blend_method = "HASHED" if tex in LEAF_TEX_PARAMS else "BLEND"
            except Exception:
                pass
    nt = mat.node_tree
    bsdf = _principled(nt)
    _in(bsdf, "Roughness").default_value = rough
    _in(bsdf, "Metallic").default_value = metal
    _in(bsdf, "Alpha").default_value = alpha
    if key == "glass":
        _in(bsdf, "Transmission Weight").default_value = 0.92
        _in(bsdf, "IOR").default_value = 1.45
        _in(bsdf, "Specular IOR Level").default_value = 1.0
        _in(bsdf, "Coat Weight").default_value = 0.5
        _in(bsdf, "Coat Roughness").default_value = 0.08
    if key == "frosted":
        _in(bsdf, "Transmission Weight").default_value = 0.55
        _in(bsdf, "IOR").default_value = 1.45
    if key in ("water","stream"):
        # 清透淺青：穿透適中（過高會變暗）、低粗糙度留天空反射
        _in(bsdf, "Transmission Weight").default_value = 0.35
        _in(bsdf, "IOR").default_value = 1.33
        _in(bsdf, "Specular IOR Level").default_value = 0.7
    if key == "ceramic":
        _in(bsdf, "Coat Weight").default_value = 0.6
        _in(bsdf, "Coat Roughness").default_value = 0.15
    if key == "light":
        _in(bsdf, "Emission Color").default_value = (*color, 1.0)
        _in(bsdf, "Emission Strength").default_value = 2.2
    if _cc0_apply(mat, key):
        try:
            mat["sb_complete"] = True
            mat["sb_version"] = 38
            mat["sb_detail"] = 7
            mat["sb_cc0"] = True
        except Exception:
            pass
        return mat

    _pos = [-1500, 500]

    def node(type_):
        n = nt.nodes.new(type_)
        _pos[0] += 190
        if _pos[0] > -350:
            _pos[0] = -1500
            _pos[1] -= 260
        n.location = (_pos[0], _pos[1])
        return n

    def math_node(operation, value2=None, clamp=True):
        n = node("ShaderNodeMath")
        try:
            n.operation = operation  # identifier，語言無關
        except Exception:
            _warn("Math 節點 operation %s 設定失敗，略過" % operation)
        try:
            n.use_clamp = clamp
        except Exception:
            pass
        if value2 is not None:
            _sock_index(n, "in", 1).default_value = value2
        return n

    def map_range(sock, from_lo, from_hi, to_lo, to_hi):
        n = node("ShaderNodeMapRange")
        _in(n, "From Min").default_value = from_lo
        _in(n, "From Max").default_value = from_hi
        _in(n, "To Min").default_value = to_lo
        _in(n, "To Max").default_value = to_hi
        if sock is not None:
            _link_sockets(nt, sock, _in(n, "Value"))
        return _out(n, "Result")

    coord = node("ShaderNodeTexCoord")

    def mapped(scale=(1.0, 1.0, 1.0)):
        m = node("ShaderNodeMapping")
        _link_sockets(nt, _out(coord, "Object"), _in(m, "Vector"))
        _in(m, "Scale").default_value = scale
        return _out(m, "Vector")

    def ramp(sock, stops):
        """stops: [(pos, 線性RGB)]；回傳 Color 輸出插座。"""
        n = node("ShaderNodeValToRGB")
        try:
            n.color_ramp.interpolation = "EASE"
        except Exception:
            pass
        elems = n.color_ramp.elements
        elems[0].position = stops[0][0]
        elems[0].color = (*stops[0][1], 1.0)
        elems[1].position = stops[-1][0]
        elems[1].color = (*stops[-1][1], 1.0)
        for pos, col in stops[1:-1]:
            try:
                el = elems.new(pos)
                el.color = (*col, 1.0)
            except Exception as e:
                _warn("色階新增失敗，略過：%s" % e)
        if sock is not None:
            _link_sockets(nt, sock, _in(n, "Fac"))
        return _out(n, "Color")

    def tone_ramp(sock, dark_f, light_f, base=None):
        base = color if base is None else base
        return ramp(sock, [(0.0, _shade(base, dark_f)),
                           (0.5, base),
                           (1.0, _shade(base, light_f))])

    def mix(fac, c1, c2, blend="MIX"):
        """fac/c1/c2 可為插座、float 或線性 RGB tuple。"""
        n = node("ShaderNodeMixRGB")
        try:
            n.blend_type = blend
        except Exception:
            pass
        if isinstance(fac, (int, float)):
            _in(n, "Fac").default_value = float(fac)
        elif fac is not None:
            _link_sockets(nt, fac, _in(n, "Fac"))
        for sock_id, c in (("Color1", c1), ("Color2", c2)):
            if isinstance(c, (tuple, list)):
                _in(n, sock_id).default_value = (*c[:3], 1.0)
            elif c is not None:
                _link_sockets(nt, c, _in(n, sock_id))
        return _out(n, "Color")

    def noise(scale, detail=5.0, roughness=0.65, distortion=0.0,
              map_scale=(1.0, 1.0, 1.0), dim4=False):
        n = node("ShaderNodeTexNoise")
        if dim4:
            _set_enum(n, "noise_dimensions", ["4D", "3D"])
        _in(n, "Scale").default_value = scale
        _in(n, "Detail").default_value = detail
        _in(n, "Roughness").default_value = roughness
        _in(n, "Distortion").default_value = distortion
        _link_sockets(nt, mapped(map_scale), _in(n, "Vector"))
        return n

    def voronoi(scale, randomness=0.85):
        n = node("ShaderNodeTexVoronoi")
        _in(n, "Scale").default_value = scale
        _in(n, "Randomness").default_value = randomness
        _link_sockets(nt, mapped(), _in(n, "Vector"))
        return n

    def wave(scale, distortion=2.0, detail=4.0, direction="X",
             profile="SIN", map_scale=(1.0, 1.0, 1.0)):
        n = node("ShaderNodeTexWave")
        _set_enum(n, "wave_type", ["BANDS", "RINGS"])
        _set_enum(n, "bands_direction", [direction, "X"])
        _set_enum(n, "wave_profile", [profile, "SIN"])
        _in(n, "Scale").default_value = scale
        _in(n, "Distortion").default_value = distortion
        _in(n, "Detail").default_value = detail
        _in(n, "Detail Scale").default_value = 2.0
        _in(n, "Detail Roughness").default_value = 0.6
        _link_sockets(nt, mapped(map_scale), _in(n, "Vector"))
        return n

    def brick(scale, width, row_h, mortar_size, c1, c2, mortar,
              offset=0.5, bias=0.0):
        n = node("ShaderNodeTexBrick")
        _in(n, "Color1").default_value = (*c1, 1.0)
        _in(n, "Color2").default_value = (*c2, 1.0)
        _in(n, "Mortar").default_value = (*mortar, 1.0)
        _in(n, "Scale").default_value = scale
        _in(n, "Mortar Size").default_value = mortar_size
        _in(n, "Bias").default_value = bias
        _in(n, "Brick Width").default_value = width
        _in(n, "Row Height").default_value = row_h
        for prop, value in (("offset", offset), ("offset_frequency", 2),
                            ("squash", 1.0), ("squash_frequency", 2)):
            try:
                setattr(n, prop, value)
            except Exception:
                pass
        _link_sockets(nt, mapped(), _in(n, "Vector"))
        return n

    def rough_from(sock, lo, hi):
        """roughness 隨紋理變化（保留 default_value 供無連線時保底）。"""
        _link_sockets(nt, map_range(sock, 0.0, 1.0, lo, hi),
                      _in(bsdf, "Roughness"))

    def bump_chain(layers):
        """layers: [(height插座, strength, distance)] 大->細串接。"""
        prev = None
        for sock, strength, distance in layers:
            b = node("ShaderNodeBump")
            _in(b, "Strength").default_value = strength
            _in(b, "Distance").default_value = distance
            if sock is not None:
                _link_sockets(nt, sock, _in(b, "Height"))
            if prev is not None:
                _link_sockets(nt, prev, _in(b, "Normal"))
            prev = _out(b, "Normal")
        if prev is not None:
            _link_sockets(nt, prev, _in(bsdf, "Normal"))

    def invert(sock):
        n = math_node("SUBTRACT")
        _sock_index(n, "in", 0).default_value = 1.0
        _link_sockets(nt, sock, _sock_index(n, "in", 1))
        return _out(n, "Value")

    def scaled(sock, factor):
        n = math_node("MULTIPLY", factor)
        _link_sockets(nt, sock, _sock_index(n, "in", 0))
        return _out(n, "Value")

    def object_random():
        n = node("ShaderNodeObjectInfo")
        return _out(n, "Random")

    def edge_light(base_sock, amount=0.25):
        """幾何 pointiness 邊緣提亮（AO/磨損感近似）。"""
        geo = node("ShaderNodeNewGeometry")
        fac = scaled(map_range(_out(geo, "Pointiness"), 0.45, 0.95,
                               0.0, 1.0), amount)
        return mix(fac, base_sock, _shade(color, 1.35))

    def finish(base_sock):
        _link_sockets(nt, base_sock, _in(bsdf, "Base Color"))

    def add_driver(sock, expression):
        try:
            drv = sock.driver_add("default_value").driver
            drv.type = "SCRIPTED"
            var = drv.variables.new()
            var.name = "frame"
            var.type = "SINGLE_PROP"
            var.targets[0].id_type = "SCENE"
            var.targets[0].id = bpy.context.scene
            var.targets[0].data_path = "frame_current"
            drv.expression = expression
        except Exception:
            pass

    def subsurface(weight, radius):
        try:
            _in(bsdf, "Subsurface Weight").default_value = weight
            _in(bsdf, "Subsurface Radius").default_value = radius
        except Exception:
            pass

    # ------------------------------------------------------------
    if tex == "terrain":
        # 地形分色：法線 Z（坡度）+ 位置 Z（高度）+ 噪聲，四段色階
        # 平地草地 -> 高處林地 -> 陡坡土 -> 崖面石，再疊細節/枯草斑。
        geo = node("ShaderNodeNewGeometry")
        sep_n = node("ShaderNodeSeparateXYZ")
        sep_p = node("ShaderNodeSeparateXYZ")
        _link_sockets(nt, _out(geo, "Normal"), _in(sep_n, "Vector"))
        _link_sockets(nt, _out(geo, "Position"), _in(sep_p, "Vector"))
        slope = map_range(_out(sep_n, "Z"), 0.45, 0.97, 1.0, 0.0)
        height = map_range(_out(sep_p, "Z"), -4.0, 22.0, 0.0, 1.0)
        n_patch = noise(0.55, 5.0)
        add1 = math_node("ADD")
        _link_sockets(nt, scaled(slope, 0.68), _sock_index(add1, "in", 0))
        _link_sockets(nt, scaled(height, 0.24), _sock_index(add1, "in", 1))
        add2 = math_node("ADD")
        _link_sockets(nt, _out(add1, "Value"), _sock_index(add2, "in", 0))
        _link_sockets(nt, scaled(_out(n_patch, "Fac"), 0.08),
                      _sock_index(add2, "in", 1))
        stops = [(pos, srgb_to_linear(col)) for pos, col in TERRAIN_STOPS_SRGB]
        base = ramp(_out(add2, "Value"), stops)
        n_fine = noise(16.0, 6.0)
        base = mix(1.0, base, tone_ramp(_out(n_fine, "Fac"), 0.70, 1.14,
                                        base=(0.5, 0.5, 0.5)), "MULTIPLY")
        dry = srgb_to_linear((0.38, 0.34, 0.18))
        base = mix(scaled(map_range(_out(n_patch, "Fac"), 0.45, 0.85,
                                    0.0, 1.0), 0.28), base, dry)
        finish(base)
        rough_from(_out(n_fine, "Fac"), 0.86, 1.0)
        bump_chain([(_out(n_patch, "Fac"), 0.35, 0.10),
                    (_out(n_fine, "Fac"), 0.30, 0.03)])
    elif tex in ("wood", "lattice"):
        # 木紋：wave 年輪（各向異性拉伸+扭曲）+ 細噪聲毛孔；
        # 格柵更深、陰影靠幾何與邊緣提亮（AO 感）。
        w = wave(5.0, distortion=3.5, detail=5.0,
                 map_scale=(1.0, 4.0, 1.0))
        base = ramp(_out(w, "Fac"),
                    [(0.0, _shade(color, 0.42)), (0.35, _shade(color, 0.78)),
                     (0.62, color), (1.0, _shade(color, 1.30))])
        n_fine = noise(30.0, 4.0, map_scale=(1.0, 6.0, 1.0))
        base = mix(1.0, base, tone_ramp(_out(n_fine, "Fac"), 0.82, 1.10,
                                        base=(0.5, 0.5, 0.5)), "MULTIPLY")
        n_stain = noise(1.4, 4.0)
        base = mix(scaled(map_range(_out(n_stain, "Fac"), 0.4, 0.9,
                                    0.0, 1.0), 0.22),
                   base, _shade(color, 0.62))
        if tex == "lattice":
            base = edge_light(base, 0.30)
        finish(base)
        rough_from(_out(w, "Fac"), 0.45, 0.68) if tex == "lattice" \
            else rough_from(_out(w, "Fac"), 0.52, 0.80)
        bump_chain([(_out(w, "Fac"), 0.50, 0.025),
                    (_out(n_fine, "Fac"), 0.28, 0.008)])
    elif tex == "bark":
        w = wave(9.0, distortion=6.0, detail=6.0,
                 map_scale=(3.0, 3.0, 0.5))
        base = tone_ramp(_out(w, "Fac"), 0.35, 1.35)
        v = voronoi(6.0, 0.9)
        base = mix(scaled(map_range(_out(v, "Distance"), 0.0, 0.35,
                                    1.0, 0.0), 0.55),
                   base, _shade(color, 0.45))
        n_fine = noise(36.0, 5.0)
        finish(base)
        rough_from(_out(n_fine, "Fac"), 0.85, 1.0)
        bump_chain([(_out(w, "Fac"), 0.85, 0.05),
                    (_out(v, "Distance"), 0.55, 0.03),
                    (_out(n_fine, "Fac"), 0.35, 0.01)])
    elif tex == "bamboo":
        # 竹節：沿 Z 的 wave 節環（暗線）+ 縱向細紋，表面微光澤
        w = wave(2.4, distortion=0.4, detail=2.0, direction="Z",
                 profile="SAW", map_scale=(1.0, 1.0, 2.0))
        base = ramp(_out(w, "Fac"),
                    [(0.0, _shade(color, 0.45)), (0.10, _shade(color, 0.80)),
                     (0.30, color), (0.85, _shade(color, 1.22)),
                     (1.0, _shade(color, 0.55))])
        n_fine = noise(8.0, 4.0, map_scale=(6.0, 6.0, 0.4))
        base = mix(1.0, base, tone_ramp(_out(n_fine, "Fac"), 0.85, 1.08,
                                        base=(0.5, 0.5, 0.5)), "MULTIPLY")
        finish(base)
        rough_from(_out(w, "Fac"), 0.30, 0.55)
        bump_chain([(_out(w, "Fac"), 0.55, 0.02),
                    (_out(n_fine, "Fac"), 0.18, 0.006)])
    elif tex == "stone":
        v = voronoi(2.6, 0.9)
        base = ramp(map_range(_out(v, "Distance"), 0.0, 0.8, 0.0, 1.0),
                    [(0.0, _shade(color, 0.42)), (0.4, _shade(color, 0.82)),
                     (1.0, _shade(color, 1.28))])
        n_mid = noise(7.0, 6.0)
        base = mix(1.0, base, tone_ramp(_out(n_mid, "Fac"), 0.72, 1.16,
                                        base=(0.5, 0.5, 0.5)), "MULTIPLY")
        n_fine = noise(34.0, 5.0)
        base = edge_light(base, 0.20)
        finish(base)
        rough_from(_out(n_mid, "Fac"), 0.68, 0.95)
        bump_chain([(_out(v, "Distance"), 0.70, 0.07),
                    (_out(n_fine, "Fac"), 0.40, 0.015)])
    elif tex == "stonewall":
        # 砌石牆：brick 砌縫（深色砂漿）+ 污漬 + 低處苔色
        b = brick(0.85, 0.95, 0.34, 0.035,
                  _shade(color, 1.12), _shade(color, 0.78),
                  srgb_to_linear((0.30, 0.27, 0.23)), offset=0.5, bias=-0.15)
        base = _out(b, "Color")
        n_stain = noise(1.6, 5.0)
        base = mix(1.0, base, tone_ramp(_out(n_stain, "Fac"), 0.68, 1.10,
                                        base=(0.5, 0.5, 0.5)), "MULTIPLY")
        moss = srgb_to_linear((0.24, 0.40, 0.22))
        base = mix(scaled(map_range(_out(n_stain, "Fac"), 0.55, 0.9,
                                    0.0, 1.0), 0.30), base, moss)
        base = edge_light(base, 0.22)
        finish(base)
        rough_from(_out(b, "Fac"), 0.72, 0.96)
        bump_chain([(invert(_out(b, "Fac")), 0.75, 0.05),
                    (_out(n_stain, "Fac"), 0.35, 0.02)])
    elif tex in ("paving", "tile"):
        # 鋪面磚縫 + 濕潤：噪聲濕斑降低 roughness 並加深顏色，
        # 溫泉區石板帶水光（roughness 0.28..0.62）。
        wet = tex == "paving"
        b = brick(1.1 if wet else 1.5, 0.85 if wet else 0.5,
                  0.85 if wet else 0.5, 0.02,
                  _shade(color, 1.10), _shade(color, 0.84),
                  srgb_to_linear((0.32, 0.30, 0.27)),
                  offset=0.5 if wet else 0.0)
        base = _out(b, "Color")
        n_patch = noise(0.8, 5.0)
        n_fine = noise(28.0, 5.0)
        base = mix(1.0, base, tone_ramp(_out(n_fine, "Fac"), 0.80, 1.12,
                                        base=(0.5, 0.5, 0.5)), "MULTIPLY")
        if wet:
            base = mix(scaled(map_range(_out(n_patch, "Fac"), 0.42, 0.78,
                                        0.0, 1.0), 0.62),
                       base, _shade(color, 0.55))
            _link_sockets(nt, map_range(_out(n_patch, "Fac"), 0.35, 0.85,
                                        0.62, 0.28),
                          _in(bsdf, "Roughness"))
        else:
            rough_from(_out(n_fine, "Fac"), 0.35, 0.60)
        finish(base)
        bump_chain([(invert(_out(b, "Fac")), 0.55, 0.03),
                    (_out(n_fine, "Fac"), 0.30, 0.01)])
    elif tex == "concrete":
        # 混凝土：模板痕（大塊 brick 分縫）+ 污漬噪聲 + 雨痕直紋
        b = brick(0.45, 1.7, 0.95, 0.012,
                  _shade(color, 1.04), _shade(color, 0.94),
                  _shade(color, 0.72), offset=0.5)
        base = _out(b, "Color")
        n_stain = noise(1.3, 6.0)
        base = mix(1.0, base, tone_ramp(_out(n_stain, "Fac"), 0.72, 1.08,
                                        base=(0.5, 0.5, 0.5)), "MULTIPLY")
        n_streak = noise(3.0, 4.0, map_scale=(7.0, 7.0, 0.30))
        base = mix(1.0, base, tone_ramp(_out(n_streak, "Fac"), 0.84, 1.04,
                                        base=(0.5, 0.5, 0.5)), "MULTIPLY")
        n_fine = noise(38.0, 4.0)
        base = edge_light(base, 0.18)
        finish(base)
        rough_from(_out(n_stain, "Fac"), 0.66, 0.90)
        bump_chain([(invert(_out(b, "Fac")), 0.40, 0.02),
                    (_out(n_fine, "Fac"), 0.32, 0.008)])
    elif tex == "context":
        # 周邊白模：低對比霧化灰綠，不搶主建築、融入霧山
        n_mid = noise(0.8, 4.0)
        base = tone_ramp(_out(n_mid, "Fac"), 0.82, 1.05)
        base = mix(0.35, base, srgb_to_linear((0.42, 0.50, 0.46)))
        finish(base)
        rough_from(_out(n_mid, "Fac"), 0.88, 0.98)
        bump_chain([(_out(n_mid, "Fac"), 0.10, 0.01)])
    elif tex == "tent":
        # 池棚：暖膜面 + 木格柵條紋遮蔽，半透明但不再是青綠水面
        w = wave(6.0, distortion=0.3, detail=2.0, map_scale=(1.0, 0.25, 1.0))
        base = ramp(_out(w, "Fac"),
                    [(0.0, _shade(color, 0.45)), (0.18, _shade(color, 0.70)),
                     (0.30, color), (1.0, _shade(color, 1.18))])
        n_fine = noise(18.0, 4.0)
        base = mix(1.0, base, tone_ramp(_out(n_fine, "Fac"), 0.88, 1.06,
                                        base=(0.5, 0.5, 0.5)), "MULTIPLY")
        finish(base)
        rough_from(_out(w, "Fac"), 0.42, 0.66)
        bump_chain([(_out(w, "Fac"), 0.45, 0.015)])
        try:
            _in(bsdf, "Transmission Weight").default_value = 0.25
        except Exception:
            pass
    elif tex == "plaster":
        n_mid = noise(2.6, 5.0)
        base = tone_ramp(_out(n_mid, "Fac"), 0.52, 0.94)
        n_streak = noise(2.0, 4.0, map_scale=(6.0, 6.0, 0.35))
        base = mix(1.0, base, tone_ramp(_out(n_streak, "Fac"), 0.90, 1.03,
                                        base=(0.5, 0.5, 0.5)), "MULTIPLY")
        n_fine = noise(42.0, 4.0)
        finish(base)
        rough_from(_out(n_mid, "Fac"), 0.68, 0.88)
        bump_chain([(_out(n_fine, "Fac"), 0.20, 0.006)])
    elif tex in ("metal", "frame"):
        n_brushed = noise(4.0, 4.0, map_scale=(26.0, 2.0, 26.0))
        base = tone_ramp(_out(n_brushed, "Fac"), 0.72, 1.25)
        n_patch = noise(1.8, 4.0)
        base = mix(1.0, base, tone_ramp(_out(n_patch, "Fac"), 0.82, 1.10,
                                        base=(0.5, 0.5, 0.5)), "MULTIPLY")
        finish(base)
        rough_from(_out(n_brushed, "Fac"),
                   0.22 if tex == "frame" else 0.26,
                   0.48 if tex == "frame" else 0.55)
        bump_chain([(_out(n_brushed, "Fac"), 0.16, 0.004)])
    elif tex == "roof_seam":
        # 深灰金屬立邊咬合（standing seam）：wave 鋸齒縫線+高光邊
        w = wave(7.0, distortion=0.15, detail=2.0, profile="SAW",
                 map_scale=(1.0, 0.22, 1.0))
        base = ramp(_out(w, "Fac"),
                    [(0.0, _shade(color, 0.38)), (0.07, _shade(color, 0.55)),
                     (0.14, _shade(color, 1.45)), (0.24, color),
                     (1.0, _shade(color, 0.88))])
        n_weather = noise(1.5, 5.0)
        base = mix(1.0, base, tone_ramp(_out(n_weather, "Fac"), 0.78, 1.12,
                                        base=(0.5, 0.5, 0.5)), "MULTIPLY")
        finish(base)
        rough_from(_out(n_weather, "Fac"), 0.38, 0.62)
        bump_chain([(_out(w, "Fac"), 0.65, 0.02)])
    elif tex == "roof_tile":
        b = brick(1.5, 0.34, 0.30, 0.03,
                  _shade(color, 1.15), _shade(color, 0.75),
                  srgb_to_linear((0.16, 0.17, 0.16)), offset=0.5, bias=-0.1)
        base = _out(b, "Color")
        n_moss = noise(2.2, 5.0)
        base = mix(scaled(map_range(_out(n_moss, "Fac"), 0.55, 0.92,
                                    0.0, 1.0), 0.35),
                   base, srgb_to_linear((0.26, 0.38, 0.24)))
        finish(base)
        rough_from(_out(n_moss, "Fac"), 0.62, 0.90)
        bump_chain([(invert(_out(b, "Fac")), 0.75, 0.04),
                    (_out(n_moss, "Fac"), 0.30, 0.015)])
    elif tex == "glass":
        # 玻璃：fresnel 掠射反射天空、正視深青穿透，邊框靠 frame 材質
        fr = node("ShaderNodeFresnel")
        _in(fr, "IOR").default_value = 1.45
        base = mix(scaled(_out(fr, "Fac"), 0.9),
                   srgb_to_linear((0.10, 0.19, 0.20)),
                   srgb_to_linear((0.78, 0.87, 0.88)))
        n_fine = noise(24.0, 3.0)
        finish(base)
        rough_from(_out(n_fine, "Fac"), 0.03, 0.09)
        bump_chain([(_out(n_fine, "Fac"), 0.05, 0.002)])
    elif tex == "frosted":
        n_mid = noise(16.0, 4.0)
        base = tone_ramp(_out(n_mid, "Fac"), 0.88, 1.06)
        finish(base)
        rough_from(_out(n_mid, "Fac"), 0.35, 0.62)
        bump_chain([(_out(n_mid, "Fac"), 0.12, 0.004)])
    elif tex == "mirror":
        fr = node("ShaderNodeFresnel")
        _in(fr, "IOR").default_value = 1.5
        base = mix(scaled(_out(fr, "Fac"), 0.5),
                   _shade(color, 0.85), _shade(color, 1.05))
        n_fine = noise(36.0, 3.0)  # 鏡面微瑕疵，避免死板全反射
        base = mix(1.0, base, tone_ramp(_out(n_fine, "Fac"), 0.96, 1.02,
                                        base=(0.5, 0.5, 0.5)), "MULTIPLY")
        finish(base)
        rough_from(_out(n_fine, "Fac"), 0.02, 0.06)
        bump_chain([(_out(n_fine, "Fac"), 0.03, 0.001)])
    elif tex == "ceramic":
        n_fine = noise(30.0, 3.0)
        base = tone_ramp(_out(n_fine, "Fac"), 0.94, 1.03)
        finish(base)
        rough_from(_out(n_fine, "Fac"), 0.12, 0.30)
        bump_chain([(_out(n_fine, "Fac"), 0.06, 0.002)])
    elif tex in ("water","stream"):
        # 水面：雙層 4D 波紋 normal（driver 流動）+ fresnel 天空倒影
        # + 深淺池色 + 焦散感亮斑；穿透看池底色。
        n_big = noise(1.6, 5.0, dim4=True)
        n_small = noise(5.5, 4.0, dim4=True)
        add_driver(_in(n_big, "W"), "frame*0.010")
        add_driver(_in(n_small, "W"), "frame*0.017+3.7")
        # V30 溪流流紋：沿流向拉伸 wave + 泡沫亮邊（driver 流動）
        flow = wave(9.0 if tex=="stream" else 4.0, distortion=2.6, detail=4.0, map_scale=(0.35,3.2,1.0))
        try: add_driver(_in(flow, "Phase Offset"), "frame*0.035")
        except Exception: pass
        fr = node("ShaderNodeFresnel")
        _in(fr, "IOR").default_value = 1.33
        deep = srgb_to_linear((0.03, 0.22, 0.24))
        shallow = srgb_to_linear((0.16, 0.44, 0.42))
        sky_ref = srgb_to_linear((0.45, 0.58, 0.60))
        base = mix(_out(n_big, "Fac"), deep, shallow)
        base = mix(scaled(_out(fr, "Fac"), 0.85), base, sky_ref)
        v = voronoi(6.0, 0.7)
        base = mix(1.0, base,
                   ramp(map_range(_out(v, "Distance"), 0.0, 0.5, 0.0, 1.0),
                        [(0.0, (0.62, 0.62, 0.62)), (0.25, (0.5, 0.5, 0.5)),
                         (1.0, (0.46, 0.46, 0.46))]), "MULTIPLY")
        base = mix(1.0, base, tone_ramp(_out(flow, "Fac"), 0.82, 1.28, base=(0.5,0.5,0.5)), "MULTIPLY")
        finish(base)
        rough_from(_out(n_small, "Fac"), 0.03, 0.10)
        bump_chain([(_out(n_big, "Fac"), 0.45, 0.04),
                    (_out(n_small, "Fac"), 0.38, 0.018)])
    elif tex == "grass":
        # 草地多層色：大尺度色斑+枯草色+細噪聲+物件隨機色差
        n_patch = noise(0.45, 5.0)
        dry = srgb_to_linear((0.30, 0.30, 0.15))
        base = mix(scaled(map_range(_out(n_patch, "Fac"), 0.35, 0.82,
                                    0.0, 1.0), 0.30), color, dry)
        n_fine = noise(22.0, 6.0)
        blade = wave(38.0, distortion=4.0, detail=3.0,
                     map_scale=(6.0, 1.0, 1.0))
        base = mix(1.0, base, tone_ramp(_out(blade, "Fac"), 0.74, 1.22,
                                        base=(0.5, 0.5, 0.5)), "MULTIPLY")
        base = mix(1.0, base, tone_ramp(_out(n_fine, "Fac"), 0.55, 1.12,
                                        base=(0.5, 0.5, 0.5)), "MULTIPLY")
        base = mix(scaled(object_random(), 0.18), base,
                   srgb_to_linear((0.18, 0.34, 0.14)))
        finish(base)
        rough_from(_out(n_fine, "Fac"), 0.88, 1.0)
        bump_chain([(_out(blade, "Fac"), 0.40, 0.012), (_out(n_fine, "Fac"), 0.32, 0.02)])
        subsurface(0.12, (0.2, 0.5, 0.2))
    elif tex == "moss":
        n_mid = noise(18.0, 6.0); n_fine = noise(48.0, 5.0)
        base = mix(_out(n_mid, "Fac"), _shade(color,0.45), srgb_to_linear((0.30,0.48,0.22)))
        finish(base); rough_from(_out(n_fine, "Fac"), 0.42, 0.78)
        bump_chain([(_out(n_mid, "Fac"),0.55,0.02),(_out(n_fine, "Fac"),0.4,0.008)])
    elif tex == "soil":
        n_mid = noise(3.0, 6.0)
        base = ramp(_out(n_mid, "Fac"),
                    [(0.0, _shade(color, 0.45)),
                     (0.45, color),
                     (0.75, srgb_to_linear(_mix_srgb(srgb, (0.58, 0.42, 0.24), 0.6))),
                     (1.0, _shade(color, 1.30))])
        v = voronoi(9.0, 0.95)
        base = mix(scaled(map_range(_out(v, "Distance"), 0.0, 0.3,
                                    1.0, 0.0), 0.45),
                   base, srgb_to_linear((0.62, 0.48, 0.28)))
        n_fine = noise(32.0, 5.0)
        finish(base)
        rough_from(_out(n_fine, "Fac"), 0.92, 1.0)
        bump_chain([(_out(v, "Distance"), 0.60, 0.04),
                    (_out(n_fine, "Fac"), 0.45, 0.015)])
    elif tex in LEAF_TEX_PARAMS:
        # 葉片：多尺度噪聲色階+物件隨機+次表面透光；葉片卡再混
        # Translucent BSDF 做逆光透光，alpha 疏密讓卡片邊緣不死板。
        n_mid = noise(9.0 if tex == "leaf" else 6.0, 6.0)
        base = ramp(_out(n_mid, "Fac"),
                    [(0.0, _shade(color, 0.40)), (0.45, _shade(color, 0.85)),
                     (0.75, color), (1.0, _shade(color, 1.45))])
        n_fine = noise(38.0, 6.0)  # V31 細葉紋
        base = mix(1.0, base, tone_ramp(_out(n_fine, "Fac"), 0.74, 1.22,
                                        base=(0.5, 0.5, 0.5)), "MULTIPLY")
        # V30 葉脈：細 wave 條紋（主脈方向拉伸）+ 葉簇 voronoi 單元色差，
        # 近景 2-5m 不再是均勻色塊
        _lp = leaf_tex_params(tex)
        vein = wave(float(_lp["vein"]), distortion=1.2, detail=3.0,
                    map_scale=(1.0, 5.0, 1.0))
        base = mix(1.0, base, tone_ramp(_out(vein, "Fac"), 0.80, 1.16,
                                        base=(0.5, 0.5, 0.5)), "MULTIPLY")
        cell = voronoi(float(_lp["cell"]), 0.9)
        base = mix(1.0, base,
                   ramp(map_range(_out(cell, "Distance"), 0.0, 0.45, 0.0, 1.0),
                        [(0.0, (0.42, 0.42, 0.42)), (0.35, (0.5, 0.5, 0.5)),
                         (1.0, (0.58, 0.58, 0.58))]), "MULTIPLY")
        base = mix(scaled(object_random(), 0.22), base,
                   srgb_to_linear((0.30, 0.45, 0.20)))
        finish(base)
        rough_from(_out(n_fine, "Fac"), 0.72, 0.94)
        bump_chain([(_out(vein, "Fac"), 0.45, 0.010),
                    (_out(n_fine, "Fac"), 0.35, 0.008)])
        subsurface(0.45, (0.2, 0.58, 0.2))  # V31 透光加強
        try:
            _in(bsdf, "Sheen Weight").default_value = 0.35
            _in(bsdf, "Sheen Color").default_value = (
                *srgb_to_linear((0.45, 0.62, 0.30)), 1.0)
        except Exception:
            pass
        if tex != "leaf":
            # V30 葉形 alpha：UV 橢圓漸層（葉形輪廓）x 噪聲破邊，
            # 卡片邊緣是葉形不是方塊
            grad = node("ShaderNodeTexGradient")
            _set_enum(grad, "gradient_type", ["SPHERICAL", "QUADRATIC_SPHERE"])
            gmap = node("ShaderNodeMapping")
            _link_sockets(nt, _out(coord, "UV"), _in(gmap, "Vector"))
            _in(gmap, "Location").default_value = (-0.5, -0.5, 0.0)
            _in(gmap, "Scale").default_value = (*_lp["shape"], 1.0)
            _link_sockets(nt, _out(gmap, "Vector"), _in(grad, "Vector"))
            shape = map_range(_out(grad, "Fac"), _lp["alpha"][0], _lp["alpha"][1], 1.0, 0.0)
            breakup = map_range(_out(n_mid, "Fac"), 0.15, 0.75, 0.55, 1.0)
            alpha_mul = math_node("MULTIPLY")
            _link_sockets(nt, shape, _sock_index(alpha_mul, "in", 0))
            _link_sockets(nt, breakup, _sock_index(alpha_mul, "in", 1))
            _link_sockets(nt, _out(alpha_mul, "Value"), _in(bsdf, "Alpha"))
            trans = node("ShaderNodeBsdfTranslucent")
            _in(trans, "Color").default_value = (
                *_shade(color, 1.25), 1.0)
            mixsh = node("ShaderNodeMixShader")
            _in(mixsh, "Fac").default_value = float(_lp["trans"])
            _link_sockets(nt, _out(bsdf, "BSDF"), _sock_index(mixsh, "in", 1))
            _link_sockets(nt, _out(trans, "BSDF"), _sock_index(mixsh, "in", 2))
            out = _find_node(nt, "ShaderNodeOutputMaterial")
            if out is not None:
                # 連到已佔用的 Surface 會取代舊連線（Blender 行為）
                _link_sockets(nt, _out(mixsh, "Shader"), _in(out, "Surface"))
    elif tex == "bloom":
        n_mid = noise(7.0, 5.0)
        base = tone_ramp(_out(n_mid, "Fac"), 0.62, 1.35)
        petal = voronoi(16.0, 0.85)
        base = mix(1.0, base,
                   ramp(map_range(_out(petal, "Distance"), 0.0, 0.4, 0.0, 1.0),
                        [(0.0, (0.70, 0.62, 0.62)), (0.3, (0.5, 0.5, 0.5)),
                         (1.0, (0.40, 0.46, 0.40))]), "MULTIPLY")
        base = mix(scaled(object_random(), 0.30), base,
                   srgb_to_linear((0.92, 0.72, 0.78)))
        finish(base)
        rough_from(_out(n_mid, "Fac"), 0.75, 0.95)
        bump_chain([(_out(petal, "Distance"), 0.45, 0.015), (_out(n_mid, "Fac"), 0.20, 0.01)])
        subsurface(0.40, (0.6, 0.3, 0.35))
    elif tex == "asphalt":
        n_fine = noise(45.0, 5.0)
        base = tone_ramp(_out(n_fine, "Fac"), 0.55, 1.45)
        n_patch = noise(0.9, 5.0)
        base = mix(1.0, base, tone_ramp(_out(n_patch, "Fac"), 0.72, 1.12,
                                        base=(0.5, 0.5, 0.5)), "MULTIPLY")
        finish(base)
        rough_from(_out(n_patch, "Fac"), 0.82, 0.98)
        bump_chain([(_out(n_fine, "Fac"), 0.45, 0.012)])
    elif tex == "emission":
        n_mid = noise(5.0, 4.0)
        finish(tone_ramp(_out(n_mid, "Fac"), 0.85, 1.10))
        rough_from(_out(n_mid, "Fac"), 0.30, 0.50)
        bump_chain([(_out(n_mid, "Fac"), 0.08, 0.004)])
    else:  # 未知紋理類型：合理保底（噪聲色階），不爆錯
        n_mid = noise(6.0, 5.0)
        finish(tone_ramp(_out(n_mid, "Fac"), 0.70, 1.18))
        rough_from(_out(n_mid, "Fac"), 0.65, 0.90)
        bump_chain([(_out(n_mid, "Fac"), 0.30, 0.02)])
    try:
        mat["sb_complete"] = True
        mat["sb_version"] = 38
        mat["sb_detail"] = 7
    except Exception:
        pass
    return mat



def apply_materials():
    """依物件名稱把程序化材質套到匯入幾何。回傳套用數量。"""
    count = 0
    for obj in bpy.data.objects:
        if obj.type != "MESH":
            continue
        if obj.name.startswith(("Tree_", "Plant_", "Person_", "Grass_",
                                   "TreeVar_", "Flower_", "Edge_",
                                   "Furn_", "Steam_")):
            continue
        try:
            existing = ""
            try:
                if obj.data.materials and obj.data.materials[0] is not None:
                    existing = obj.data.materials[0].name
            except Exception:
                existing = ""
            key = material_key_for_names(obj.name, existing)
            mat = make_material(key)
            if obj.data.materials:
                obj.data.materials[0] = mat
            else:
                obj.data.materials.append(mat)
            # V30 屋頂面判定：牆面類建築的上表面（法線朝上、高度
            # 達建築上部）改套深色屋頂材質，禁止整片死白屋頂。
            if key in ("wall", "concrete", "default"):
                try:
                    polys = list(obj.data.polygons)
                    up = [p for p in polys
                          if p.normal.z > 0.62 and p.center.z > 3.5]
                    if up:
                        top = max(p.center.z for p in up)
                        roof_polys = [p for p in up
                                      if p.center.z > top - 2.2]
                        if roof_polys:
                            roof_mat = make_material("roof")
                            slot = None
                            for i, m in enumerate(obj.data.materials):
                                if m is roof_mat:
                                    slot = i
                                    break
                            if slot is None:
                                obj.data.materials.append(roof_mat)
                                slot = len(obj.data.materials) - 1
                            for p in roof_polys:
                                p.material_index = slot
                except Exception as e:
                    _warn("物件 %s 屋頂面判定跳過：%s" % (obj.name, e))
            count += 1
        except Exception as e:
            _warn("物件 %s 套材質失敗，跳過：%s" % (obj.name, e))
    return count


def _ensure_world_nodes():
    """確保 SB_World 與天空/背景/霧/輸出節點存在，回傳節點 dict。

    全部以 bl_idname 建立/查找（語言無關）；缺哪個補哪個並連線，
    讓光影預設在未匯入或節點被刪時也能套用。
    """
    world = bpy.data.worlds.get("SB_World") or bpy.data.worlds.new("SB_World")
    bpy.context.scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nodes = {}
    for key, bl_idname in (("out", "ShaderNodeOutputWorld"),
                           ("bg", "ShaderNodeBackground"),
                           ("sky", "ShaderNodeTexSky"),
                           ("vol", "ShaderNodeVolumeScatter")):
        node = _find_node(nt, bl_idname)
        if node is None:
            node = nt.nodes.new(bl_idname)
        nodes[key] = node
    _set_enum(nodes["sky"], "sky_type", ["NISHITA", "PREETHAM", "HOSEK_WILKIE"])
    try:
        nodes["sky"].altitude = 233.0
    except Exception:
        pass
    if not getattr(_in(nodes["bg"], "Color"), "is_linked", False):
        _link_sockets(nt, _out(nodes["sky"], "Color"), _in(nodes["bg"], "Color"))
    if not getattr(_in(nodes["out"], "Surface"), "is_linked", False):
        _link_sockets(nt, _out(nodes["bg"], "Background"),
                      _in(nodes["out"], "Surface"))
    if not getattr(_in(nodes["out"], "Volume"), "is_linked", False):
        _link_sockets(nt, _out(nodes["vol"], "Volume"),
                      _in(nodes["out"], "Volume"))
    nodes["nt"] = nt
    return nodes


def _ensure_sun():
    sun_data = bpy.data.lights.get("SB_Sun") or bpy.data.lights.new("SB_Sun", "SUN")
    sun = bpy.data.objects.get("SB_Sun")
    if sun is None:
        sun = bpy.data.objects.new("SB_Sun", sun_data)
        bpy.context.scene.collection.objects.link(sun)
    return sun


def _apply_light_values(az, el, sun_energy, sun_color, world_strength,
                        exposure, fog_density, fog_color, fog_aniso,
                        lamp_energy, interior_energy, emission,
                        air_density=1.0, dust_density=0.6,
                        sun_angle_deg=1.2, steam_density=0.012,
                        steam_color=(0.95, 0.93, 0.88),
                        steam_emission=0.0):
    """把一組光影數值寫入世界/太陽/燈光/曝光（預設與匯入共用）。"""
    nodes = _ensure_world_nodes()
    sky, bg, vol = nodes["sky"], nodes["bg"], nodes["vol"]
    try:
        sky.sun_elevation = math.radians(el)
        sky.sun_rotation = math.radians(az)
    except Exception:
        pass
    for prop, value in (("air_density", air_density),
                        ("dust_density", dust_density)):
        try:
            setattr(sky, prop, value)
        except Exception:
            pass
    _in(bg, "Strength").default_value = world_strength
    _in(vol, "Density").default_value = fog_density
    _in(vol, "Color").default_value = (*fog_color, 1.0)
    try:
        _in(vol, "Anisotropy").default_value = fog_aniso
    except Exception:
        pass
    sun = _ensure_sun()
    sun.data.energy = sun_energy
    try:
        sun.data.color = sun_color
        # 太陽角：白天小角度銳利接觸陰影、黃昏大角度柔邊
        sun.data.angle = math.radians(sun_angle_deg)
    except Exception:
        pass
    sun.rotation_euler = (math.radians(max(2.0, 90.0 - el)), 0.0,
                          math.radians(az + 180.0))
    # 景觀燈 / 室內暖光依預設開關強度
    for obj in bpy.data.objects:
        if getattr(obj, "type", "") != "LIGHT":
            continue
        if obj.name.startswith("SB_Lamp_"):
            obj.data.energy = lamp_energy
            try:
                obj.data.color = (1.0, 0.72, 0.42)
                obj.data.shadow_soft_size = 0.30
                obj.data.use_custom_distance = True
                obj.data.cutoff_distance = 18.0
            except Exception:
                pass
        elif obj.name in ("SB_LobbyLight", "SB_DiningLight", "SB_HallLight"):
            obj.data.energy = interior_energy
            try:
                obj.data.color = (1.0, 0.80, 0.58)
            except Exception:
                pass
    # 燈具自發光材質（若已建立）
    light_mat = bpy.data.materials.get("SB_light")
    if light_mat is not None and getattr(light_mat, "node_tree", None):
        bsdf = _find_node(light_mat.node_tree, "ShaderNodeBsdfPrincipled")
        if bsdf is not None:
            _in(bsdf, "Emission Strength").default_value = emission
    # 池面蒸氣體積盒（若已建立）：密度/顏色/微自發光隨預設
    steam_mat = bpy.data.materials.get("SB_Steam")
    if steam_mat is not None and getattr(steam_mat, "node_tree", None):
        vol_node = _find_node(steam_mat.node_tree,
                              "ShaderNodeVolumePrincipled")
        if vol_node is not None:
            _in(vol_node, "Density").default_value = steam_density
            _in(vol_node, "Color").default_value = (*steam_color, 1.0)
            _in(vol_node, "Anisotropy").default_value = 0.35
            _in(vol_node, "Emission Color").default_value = (
                1.0, 0.72, 0.45, 1.0)
            _in(vol_node, "Emission Strength").default_value = steam_emission
    sc = bpy.context.scene
    try:
        sc.view_settings.exposure = exposure
    except Exception:
        pass
    # AgX 優先（電影感、低飽和），舊版備援 Filmic；look 用 Medium
    # Contrast 而非 High，避免 AgX 把森林綠壓灰。
    _set_enum(sc.view_settings, "view_transform", ["AgX", "Filmic", "Standard"])
    _set_enum(sc.view_settings, "look",
              ["Medium Contrast", "AgX - Medium Contrast",
               "Medium High Contrast", "None"])


def apply_light_preset(name):
    """一鍵光影預設：day 白天清新 / afternoon 午後暖陽 / dusk 黃昏燈火。

    同時調整太陽角度/能量/顏色、世界強度、曝光、景觀燈/室內暖光、
    霧密度與顏色、燈具自發光。不需重新匯入場景包。
    """
    preset = light_preset(name)
    key = name if name in LIGHT_PRESETS else "day"
    _apply_light_values(
        preset["sunAzimuthDeg"], preset["sunElevationDeg"],
        preset["sunEnergy"], preset["sunColor"], preset["worldStrength"],
        preset["exposure"], preset["fogDensity"], preset["fogColor"],
        preset["fogAnisotropy"], preset["lampEnergy"],
        preset["interiorEnergy"], preset["emissionStrength"],
        preset["airDensity"], preset["dustDensity"],
        sun_angle_deg=preset.get("sunAngleDeg", 1.2),
        steam_density=preset.get("steamDensity", 0.012),
        steam_color=preset.get("steamColor", (0.95, 0.93, 0.88)),
        steam_emission=preset.get("steamEmission", 0.0))
    _CURRENT_PRESET[0] = key
    try:
        bpy.context.scene["sb_light_preset"] = key
    except Exception:
        pass
    if not _IN_RENDER_SAFETY[0]:
        _SAFETY_PENDING[0] = True  # fix4：出圖前自動保底（見 render_still）
    return preset


def current_light_preset():
    try:
        value = bpy.context.scene.get("sb_light_preset")
        if value in LIGHT_PRESETS:
            return value
    except Exception:
        pass
    return _CURRENT_PRESET[0]


def setup_world(scene):
    """天空（Nishita）、太陽、霧體積、景觀燈。

    匯入光影規則（V27）：場景時間明確為白天（太陽高度 >= 12 度）
    就尊重工作台時間，只加明亮溫暖的下限保底；黃昏/夜間或未指定
    則預設套「白天清新」避免黑圖（fix2 保底保留），黃昏氛圍請按
    面板「黃昏燈火」。
    """
    env = scene.get("environment", {})
    time_min = env.get("timeMinutes", 1047)
    manual_az = env.get("sunAzimuthDeg") if not env.get("linkSun", True) else None
    az, el, strength = sun_position(time_min, manual_az)
    dark = el < 12.0
    # 景觀燈物件先建立，之後由預設/保底數值統一設定強度
    col = _collection("SB_燈光")
    for old in [o for o in col.objects]:
        bpy.data.objects.remove(old, do_unlink=True)
    for i, lamp in enumerate(scene.get("lamps", [])):
        try:
            data = bpy.data.lights.new("SB_Lamp_%d" % i, "POINT")
        except Exception as e:
            _warn("景觀燈 %d 建立失敗，跳過：%s" % (i, e))
            continue
        data.energy = 4.0
        data.color = (1.0, 0.72, 0.42)
        try:
            data.shadow_soft_size = 0.35
        except Exception:
            pass
        obj = bpy.data.objects.new("SB_Lamp_%d" % i, data)
        obj.location = (lamp["x"], lamp["y"], lamp["z"])
        col.objects.link(obj)
    if dark:
        _warn("場景時間 %s 為黃昏/夜間，匯入預設套「白天清新」出圖，"
              "避免全黑試算圖；黃昏氛圍請按面板「黃昏燈火」"
              % time_label(time_min))
        preset = apply_light_preset("day")
        return preset["sunAzimuthDeg"], preset["sunElevationDeg"]
    # 白天：尊重場景時間，但世界/太陽/曝光加下限，太陽色依高度暖化
    cloud = float(env.get("cloud", 14)) / 100.0
    fog = float(env.get("fog", 24)) / 100.0
    warmth = min(1.0, max(0.0, (45.0 - el) / 35.0))  # 低角度更暖
    sun_color = (1.0, 0.96 - 0.18 * warmth, 0.90 - 0.34 * warmth)
    _apply_light_values(
        az, el,
        sun_energy=max(2.8, 3.6 * strength), sun_color=sun_color,
        world_strength=max(0.55, 0.90 * strength * (1.0 - 0.45 * cloud)),
        exposure=-0.20,
        fog_density=min(0.00015, 0.0005 * fog),
        fog_color=(0.78, 0.86, 0.85), fog_aniso=0.35,
        lamp_energy=6.0, interior_energy=180.0, emission=1.6,
        air_density=1.0, dust_density=0.8)
    _CURRENT_PRESET[0] = None  # 尊重場景時間，非預設
    try:
        bpy.context.scene["sb_light_preset"] = "scene"
    except Exception:
        pass
    return az, el


def apply_day_preview():
    """fix2 相容：一鍵白天預覽 = V27「白天清新」預設。"""
    return apply_light_preset("day")


def make_steam_material():
    """池面蒸氣材質：Principled Volume 低密度暖色體積（無表面）。"""
    mat = bpy.data.materials.get("SB_Steam")
    if mat is None:
        mat = bpy.data.materials.new("SB_Steam")
    mat.use_nodes = True
    nt = mat.node_tree
    vol = _find_node(nt, "ShaderNodeVolumePrincipled")
    if vol is None:
        try:
            nt.nodes.clear()
        except Exception:
            pass
        vol = nt.nodes.new("ShaderNodeVolumePrincipled")
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        _link_sockets(nt, _out(vol, "Volume"), _in(out, "Volume"))
    preset = light_preset(current_light_preset() or "day")
    _in(vol, "Density").default_value = preset.get("steamDensity", 0.012)
    _in(vol, "Color").default_value = (
        *preset.get("steamColor", (0.95, 0.93, 0.88)), 1.0)
    _in(vol, "Anisotropy").default_value = 0.35
    _in(vol, "Emission Color").default_value = (1.0, 0.72, 0.45, 1.0)
    _in(vol, "Emission Strength").default_value = preset.get(
        "steamEmission", 0.0)
    return mat


def build_steam(scene):
    """在水體上方建立蒸氣體積盒（上限 12 盒，8GB 體積成本受控）。"""
    plan = steam_plan(scene.get("objects", []))
    col = _collection("SB_蒸氣_可替換資產")
    for old in list(col.objects):
        bpy.data.objects.remove(old, do_unlink=True)
    if not plan:
        return 0
    mat = make_steam_material()
    # 共用單位立方 mesh，逐盒只改 scale（實例化省記憶體）
    src = _primitive("cube", "SteamSrc", (0, 0, -60), (1, 1, 1), mat, col)
    src.hide_render = True
    src.hide_viewport = True
    for i, pt in enumerate(plan):
        dup = src.copy()
        dup.name = "Steam_%d" % i
        dup.location = (pt["x"], pt["y"], pt["z"])
        dup.scale = (pt["l"] / 2.0, pt["w"] / 2.0, pt["h"] / 2.0)
        dup.rotation_euler = (0, 0, math.radians(pt["angleDeg"]))
        dup.hide_render = False
        dup.hide_viewport = False
        try:
            dup.display_type = "WIRE"  # 檢視窗只看框線，不擋構圖
        except Exception:
            pass
        col.objects.link(dup)
    return len(plan)


def move_camera_aerial():
    """鏡頭移到安全園區鳥瞰並對準中心（54,-8,2），出圖前保底構圖。"""
    from mathutils import Vector
    cam = bpy.context.scene.camera or bpy.data.objects.get("SB_Camera")
    if cam is None:
        raise RuntimeError("找不到相機，請先匯入場景包")
    target = Vector((54.0, -8.0, 2.0))  # V36：Blender 座標中心
    loc = Vector((54.0 - 62.0, -8.0 - 70.0, 58.0))
    cam.location = loc
    cam.rotation_euler = (target - loc).to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = 32.0
    cam.data.clip_start = 0.1
    cam.data.clip_end = 1200.0
    try:
        cam.data.dof.use_dof = False
    except Exception:
        pass
    if cam.animation_data:
        cam.animation_data_clear()
    bpy.context.scene.camera = cam
    return tuple(loc), tuple(target)


def render_mean_brightness():
    """渲染後取 Render Result 平均亮度（抽樣），過低回傳低值供警告。"""
    try:
        img = bpy.data.images.get("Render Result")
    except Exception:
        return None
    if img is None or not getattr(img, "pixels", None):
        return None
    px = img.pixels
    step = max(4, (len(px) // 4 // 4000) * 4)
    vals = [px[i] for i in range(0, len(px), step)]
    return sum(vals) / len(vals) if vals else None


# ============================================================
# fix3 保底出圖：渲染專屬路徑全檢查，不賭單一黑圖根因
# ============================================================
_LAST_RENDER_CHECK = [None]   # 最近一次出圖檢查清單（面板顯示）
_LAST_RENDER_FIXES = [[]]     # 最近一次保底修正清單（面板顯示）

# 各預設的保底下限：黃昏保留氛圍但不得全黑；force 時一律白天強保底
_SAFETY_FLOORS = {
    "day":       {"sun": 2.7, "world": 0.45, "exposure": -0.55},
    "afternoon": {"sun": 2.5, "world": 0.45, "exposure": -0.30},
    "dusk":      {"sun": 1.4, "world": 0.50, "exposure": 0.30},
}
_SAFETY_FORCE = {"sun": 6.0, "world": 2.00, "exposure": 0.80}
# 簡單明亮天空色（線性值）：取代 Nishita 天空紋理，排除天空節點
# 連線/太陽高度/輸出節點異常造成世界全黑的可能。
_SAFETY_SKY_COLOR = (0.20, 0.36, 0.56, 1.0)


def _disconnect_input(node_tree, socket):
    """移除連到 socket 的所有連線（真實 Blender 與 mock 皆可）。"""
    if node_tree is None or socket is None:
        return 0
    removed = 0
    for link in list(node_tree.links):
        to_sock = getattr(link, "to_socket", None)
        if to_sock is None and isinstance(link, (tuple, list)) \
                and len(link) == 2:
            to_sock = link[1]
        if to_sock is socket:
            try:
                node_tree.links.remove(link)
            except Exception:
                try:
                    node_tree.links.remove(link)
                except Exception:
                    pass
            removed += 1
    if removed:
        try:
            socket.is_linked = False
        except Exception:
            pass
    return removed


def _force_link(node_tree, from_socket, to_socket):
    """先斷開 to_socket 舊連線再連上，確保連線唯一且正確。"""
    _disconnect_input(node_tree, to_socket)
    return _link_sockets(node_tree, from_socket, to_socket)


def _camera_needs_aerial(cam):
    """鏡頭是否落在地下/過遠/蒸氣盒內，需要鳥瞰保底。"""
    if cam is None:
        return True
    try:
        x, y, z = (float(cam.location[0]), float(cam.location[1]),
                   float(cam.location[2]))
    except Exception:
        return True
    if z < 0.2:  # V36：低角度眼高鏡頭是刻意的，不再搬去鳥瞰
        return True
    if (x - 54.0) ** 2 + (y + 8.0) ** 2 > 350.0 ** 2:
        return True
    for obj in bpy.data.objects:
        if not obj.name.startswith("Steam_"):
            continue
        try:
            ox, oy, oz = obj.location
            sx, sy, sz = (abs(obj.scale[0]), abs(obj.scale[1]),
                           abs(obj.scale[2]))
            if (abs(x - ox) <= sx and abs(y - oy) <= sy
                    and abs(z - oz) <= sz):
                return True
        except Exception:
            continue
    return False


def ensure_render_safety(preview=True, engine="EEVEE", force=False):
    """出圖前強制檢查並修正所有可能造成黑圖的渲染專屬設定。

    回傳 (checklist, fixes)：checklist 為太陽能量/世界強度/曝光/
    體積開關/鏡頭位置/預設；fixes 為實際改了什麼（面板列出）。
    預設不被舊場景時間覆寫：已知預設先重套一次再加下限；未知
    預設（尊重場景時間）只加下限、不改時間氛圍，force 時才改白天。
    """
    fixes = []
    _IN_RENDER_SAFETY[0] = True   # fix4：內部重套預設不再標記待保底
    _SAFETY_PENDING[0] = False
    sc = bpy.context.scene
    preset_key = current_light_preset()
    if force:
        apply_light_preset("day")
        preset_key = "day"
        fixes.append("強制保底：改套白天清新預設")
    elif preset_key in LIGHT_PRESETS:
        # 重套目前預設，確保出圖路徑不被舊時間/舊值覆寫
        apply_light_preset(preset_key)
    floors = _SAFETY_FORCE if force else _SAFETY_FLOORS.get(
        preset_key or "day", _SAFETY_FLOORS["day"])

    # 1) 世界：簡單明亮天空色 + 強度下限，斷開天空紋理與世界體積
    nodes = _ensure_world_nodes()
    nt, bg, out, vol = nodes["nt"], nodes["bg"], nodes["out"], nodes["vol"]
    if _disconnect_input(nt, _in(bg, "Color")):
        fixes.append("世界背景改簡單明亮天空色（斷開天空紋理）")
    _in(bg, "Color").default_value = _SAFETY_SKY_COLOR
    world_strength = _in(bg, "Strength").default_value or 0.0
    if world_strength < floors["world"]:
        _in(bg, "Strength").default_value = floors["world"]
        fixes.append("世界強度 %.2f -> %.2f" % (world_strength,
                                                floors["world"]))
        world_strength = floors["world"]
    _force_link(nt, _out(bg, "Background"), _in(out, "Surface"))
    try:
        out.is_active_output = True
    except Exception:
        pass
    volume_on = False
    if _disconnect_input(nt, _in(out, "Volume")):
        fixes.append("斷開世界體積散射（霧不再遮黑鏡頭）")
    try:
        _in(vol, "Density").default_value = 0.0
    except Exception:
        pass

    # 2) 蒸氣體積盒：Eevee 試算預設關閉；正式圖密度封頂
    steam_hidden = 0
    for obj in bpy.data.objects:
        if obj.name.startswith("Steam_") and not obj.hide_render:
            if preview or force:
                obj.hide_render = True
                steam_hidden += 1
            else:
                volume_on = True
    if steam_hidden:
        fixes.append("Eevee 試算關閉蒸氣體積盒 %d 個" % steam_hidden)
    steam_mat = bpy.data.materials.get("SB_Steam")
    if steam_mat is not None and getattr(steam_mat, "node_tree", None):
        vol_node = _find_node(steam_mat.node_tree,
                              "ShaderNodeVolumePrincipled")
        if vol_node is not None:
            density = _in(vol_node, "Density").default_value or 0.0
            cap = 0.0 if (preview or force) else 0.004
            if density > cap:
                _in(vol_node, "Density").default_value = cap
                fixes.append("蒸氣密度 %.3f -> %.3f" % (density, cap))

    # 3) 太陽：能量下限、方向依預設、不得隱藏
    sun = _ensure_sun()
    if getattr(sun, "hide_render", False):
        sun.hide_render = False
        fixes.append("太陽取消隱藏渲染")
    if sun.data.energy < floors["sun"]:
        fixes.append("太陽能量 %.2f -> %.2f" % (sun.data.energy,
                                                floors["sun"]))
        sun.data.energy = floors["sun"]
    preset = LIGHT_PRESETS.get(preset_key or "day", LIGHT_PRESETS["day"])
    az, el = preset["sunAzimuthDeg"], preset["sunElevationDeg"]
    sun.rotation_euler = (math.radians(max(2.0, 90.0 - el)), 0.0,
                          math.radians(az + 180.0))
    try:
        sun.data.use_shadow = True
    except Exception:
        pass

    # 4) 曝光 / view transform / film / compositor / sequencer
    exposure = sc.view_settings.exposure
    if exposure < floors["exposure"]:
        sc.view_settings.exposure = floors["exposure"]
        fixes.append("曝光 %.2f -> %.2f" % (exposure, floors["exposure"]))
        exposure = floors["exposure"]
    _set_enum(sc.view_settings, "view_transform",
              ["AgX", "Filmic", "Standard"])
    _set_enum(sc.view_settings, "look",
              ["Medium Contrast", "AgX - Medium Contrast", "None"])
    try:
        sc.view_settings.gamma = 1.0
    except Exception:
        pass
    for prop, label in (("film_transparent", "關閉透明底片"),
                        ("use_compositing", "關閉合成器覆寫"),
                        ("use_sequencer", "關閉序列編輯器覆寫")):
        try:
            if getattr(sc.render, prop):
                setattr(sc.render, prop, False)
                fixes.append(label)
        except Exception:
            pass

    # 5) Eevee 體積/光追：試算關閉，排除體積遮黑與光追異常
    if engine == "EEVEE":
        eevee_off = []
        for prop in ("use_volumetric_lights", "use_volumetric_shadows"):
            try:
                if getattr(sc.eevee, prop):
                    setattr(sc.eevee, prop, False)
                    eevee_off.append(prop)
            except Exception:
                pass
        if preview or force:
            try:
                if sc.eevee.use_raytracing:
                    sc.eevee.use_raytracing = False
                    eevee_off.append("use_raytracing")
            except Exception:
                pass
        if eevee_off:
            fixes.append("Eevee 關閉 " + "/".join(eevee_off))

    # 6) 圖層：集合不得排除/隱藏渲染
    try:
        stack = [bpy.context.view_layer.layer_collection]
        while stack:
            lc = stack.pop()
            if getattr(lc, "exclude", False):
                lc.exclude = False
                fixes.append("圖層集合取消排除：" + str(
                    getattr(lc, "name", "?")))
            if getattr(lc, "hide_viewport", False):
                lc.hide_viewport = False
            stack.extend(list(getattr(lc, "children", []) or []))
    except Exception:
        pass

    # 7) 鏡頭：異常位置或 force 時鳥瞰保底；clip 保底
    cam = sc.camera or bpy.data.objects.get("SB_Camera")
    if force or _camera_needs_aerial(cam):
        move_camera_aerial()
        cam = sc.camera
        fixes.append("鏡頭移到園區鳥瞰保底")
    if cam is not None:
        if getattr(cam, "hide_render", False):
            cam.hide_render = False
            fixes.append("鏡頭取消隱藏渲染")
        try:
            if cam.data.clip_end < 1000.0:
                cam.data.clip_end = 1200.0
                fixes.append("鏡頭 clip_end 拉到 1200m")
            if cam.data.clip_start > 0.5:
                cam.data.clip_start = 0.1
        except Exception:
            pass
        sc.camera = cam

    checklist = {
        "preset": preset_key or "scene",
        "sunEnergy": round(float(sun.data.energy), 2),
        "worldStrength": round(float(world_strength), 2),
        "exposure": round(float(exposure), 2),
        "volume": "開" if volume_on else "關",
        "camera": cam.name if cam else "（無）",
        "cameraLocation": [round(float(v), 1) for v in cam.location]
        if cam else None,
        "engine": engine,
        "preview": bool(preview),
    }
    _LAST_RENDER_CHECK[0] = checklist
    _LAST_RENDER_FIXES[0] = fixes
    try:
        sc["sb_render_check"] = json.dumps(checklist, ensure_ascii=False)
        sc["sb_render_fixes"] = json.dumps(fixes, ensure_ascii=False)
    except Exception:
        pass
    print("[日光之湯][出圖檢查] " + json.dumps(checklist,
                                                  ensure_ascii=False))
    for fix in fixes:
        print("[日光之湯][保底修正] " + fix)
    _IN_RENDER_SAFETY[0] = False
    return checklist, fixes


def render_still_safe(output_path, preview=False, engine="EEVEE"):
    """保底出圖：檢查修正 -> 渲染 -> 過暗自動強保底重出一次。

    回傳 (brightness, fixes, retried)。亮度無法抽樣時不重出。
    """
    _, fixes = ensure_render_safety(preview=preview, engine=engine)
    render_still(output_path, preview=preview)
    bright = render_mean_brightness()
    retried = False
    if bright is not None and bright < 0.05:
        _warn("出圖平均亮度過低（%.3f），自動以強保底重出一次" % bright)
        _, retry_fixes = ensure_render_safety(
            preview=preview, engine=engine, force=True)
        fixes = fixes + ["亮度過低自動重出"] + retry_fixes
        _LAST_RENDER_FIXES[0] = fixes
        render_still(output_path, preview=preview)
        bright = render_mean_brightness()
        retried = True
    return bright, fixes, retried


def _primitive(kind, name, location, scale, material=None, collection=None,
               rotation=(0, 0, 0)):
    ops = {
        "cone": bpy.ops.mesh.primitive_cone_add,
        "cylinder": bpy.ops.mesh.primitive_cylinder_add,
        "ico": bpy.ops.mesh.primitive_ico_sphere_add,
        "cube": bpy.ops.mesh.primitive_cube_add,
        "plane": bpy.ops.mesh.primitive_plane_add,
        "uv": bpy.ops.mesh.primitive_uv_sphere_add,
        "torus": bpy.ops.mesh.primitive_torus_add,
    }
    if kind == "ico":
        # V36：ico 細分 3 + 半徑擾動，消菱形色階面（共用 mesh 成本低）
        try:
            ops[kind](subdivisions=3, radius=1.0,
                      location=location, rotation=rotation)
        except Exception:
            ops[kind](location=location, rotation=rotation)
    else:
        ops[kind](location=location, rotation=rotation)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = scale
    # V30：團塊/錐體平滑著色 + ico 頂點擾動，消菱形色階面
    if kind in ("ico", "cone", "uv", "cylinder"):
        try:
            for poly in obj.data.polygons:
                poly.use_smooth = True
        except Exception:
            pass
    if kind == "ico":
        try:
            import random as _rnd
            _r = _rnd.Random((hash(name) ^ int(location[2] * 977)) & 0xffff)
            for v in obj.data.vertices:
                f = _r.uniform(0.72, 1.28)
                v.co = (v.co[0] * f, v.co[1] * _r.uniform(0.75, 1.25),
                        v.co[2] * _r.uniform(0.78, 1.20))
        except Exception:
            pass
    if material is not None:
        obj.data.materials.append(material)
    if collection is not None:
        _link(obj, collection)
    return obj


def build_tree_variant(form, seed, collection, far=False, detail="full",
                       card_count=None):
    """建立一棵程序化樹（單位高度 1，之後以 scale 放大到設計尺寸）。

    V27 深化：主幹+2-4 分枝、葉片卡雙層（外層亮/內層暗，交錯
    排列讓預算截斷時仍保留明暗混合）、竹稈節環+竹材質節紋、
    松樹平台針葉團+斜枝、針葉錐層；far=True 用霧化色且簡化
    （森林層次：遠樹簡化+霧化、近樹細節）。detail: full 設計
    植栽 / forest 近森林 / far 遠森林（團塊與分枝遞減，8GB）。
    葉片卡物件名稱含 _card，散佈時依預算決定每棵保留幾張。
    回傳根物件（Empty）；子物件共用 mesh 複製，可整組替換資產。
    """
    p = tree_form_params(form, seed)
    rng = random.Random(999 + seed * 31)
    suffix = "_far" if far else ""
    root = bpy.data.objects.new(
        "TreeVar_%s_%d%s" % (form, seed, suffix), None)
    collection.objects.link(root)
    bark = make_material("bark")
    if far:
        leaf = make_material("leaf_far")
        leaf2 = make_material("leaf_far")
        card_outer = make_material("leaf_card_far")
        card_inner = make_material("leaf_card_far")
    else:
        leaf = make_material(p["leaf_key"])
        leaf2 = make_material(p["leaf2_key"])
        card_outer = make_material(p["leaf_key"])
        card_inner = make_material("leaf_card_dark")
    parts = []

    def add(kind, loc, scale, mat, rot=(0, 0, 0), card=False):
        name = root.name + ("_card" if card else "_p")
        o = _primitive(kind, name, loc, scale, mat, collection, rot)
        o.parent = root
        parts.append(o)
        return o

    def add_cards(count, center_z, radius, z_spread, size):
        """雙層葉片卡：外層亮（半徑大）/內層暗（半徑小）交錯。

        交錯排列確保散佈預算截斷（森林每棵只給幾張）時仍同時
        保留外亮與內暗，不會只剩暗內層。
        """
        count = min(int(count), MAX_LEAF_CARDS_PER_TREE)
        inner_n = int(round(count * p["inner_card_ratio"]))
        seq = []
        oi = ii = 0
        while oi < count - inner_n or ii < inner_n:
            if oi < count - inner_n:
                seq.append(False)
                oi += 1
            if ii < inner_n:
                seq.append(True)
                ii += 1
        for i, inner in enumerate(seq):
            a = i * 2.39996 + rng.uniform(-0.4, 0.4)
            if inner:
                rr = radius * rng.uniform(0.38, 0.68)
                mat = card_inner
                sc = size * rng.uniform(0.85, 1.30)
            else:
                rr = radius * rng.uniform(0.78, 1.08)
                mat = card_outer if i % 3 else leaf
                sc = size * rng.uniform(0.70, 1.15)
            z = center_z + rng.uniform(-z_spread, z_spread)
            if not inner:
                z += z_spread * 0.25  # 外層偏上受光
            add("plane",
                (math.cos(a) * rr, math.sin(a) * rr,
                 min(1.02, max(0.08, z))),
                (sc, sc * rng.uniform(0.7, 1.1), 1.0), mat,
                (rng.uniform(-0.9, 0.9), rng.uniform(-0.9, 0.9),
                 rng.uniform(0, math.tau)),
                card=True)

    def add_branches(count, base_z, length, radius):
        """主幹分枝：斜向圓柱伸入樹冠（近看有骨架）。"""
        if detail == "far":
            count = min(count, 2)
        for i in range(count):
            a = i * (math.tau / max(1, count)) + rng.uniform(-0.35, 0.35)
            tilt = rng.uniform(0.55, 0.95)
            add("cylinder",
                (math.cos(a) * length * 0.32, math.sin(a) * length * 0.32,
                 base_z + length * 0.30),
                (radius, radius, length * 0.5), bark,
                (tilt * math.sin(a), -tilt * math.cos(a), 0))

    cards = p["cards"] if card_count is None else int(card_count)
    blobs = p["blobs"]
    if detail == "far":
        blobs = max(3, blobs - 2)
    elif detail == "forest":
        blobs = max(4, blobs - 1)
    th = p["trunk_h"]
    if form == "bamboo":
        culm = make_material("bamboo")
        culms = 5 if detail != "full" else 7
        for i in range(culms):
            a = i * 0.9
            x, y = math.cos(a) * 0.055, math.sin(a) * 0.055
            lean = (rng.uniform(-0.05, 0.05), rng.uniform(-0.05, 0.05), 0)
            # 兩段竹稈 + 節環（torus），節紋另由 bamboo 材質 bump
            add("cylinder", (x, y, 0.23), (p["trunk_r"], p["trunk_r"], 0.23),
                culm, lean)
            add("cylinder", (x * 1.15, y * 1.15, 0.69),
                (p["trunk_r"] * 0.85, p["trunk_r"] * 0.85, 0.23),
                culm, lean)
            add("torus", (x * 1.07, y * 1.07, 0.46),
                (p["trunk_r"] * 1.05, p["trunk_r"] * 1.05,
                 p["trunk_r"] * 0.55), culm)
            add("ico", (x * 2.2, y * 2.2, rng.uniform(0.74, 0.98)),
                (0.11, 0.11, 0.18), leaf)
        add_cards(cards, 0.86, 0.17, 0.14, 0.13)
    elif form == "conifer":
        add("cone", (0, 0, th / 2),
            (p["trunk_r"] * 1.5, p["trunk_r"] * 1.5, th / 2), bark)
        for i in range(blobs):
            t = i / max(1, blobs - 1)
            r = p["canopy_r"] * (1.0 - 0.66 * t) * rng.uniform(0.88, 1.10)
            # V36 針葉層改不規則團塊（ico 擾動），不再是圓錐/菱形
            add("ico",
                (rng.uniform(-0.03, 0.03), rng.uniform(-0.03, 0.03),
                 th + 0.08 + t * 0.60),
                (r, r * rng.uniform(0.82, 1.05), 0.19),
                leaf if i % 2 else leaf2,
                (rng.uniform(-0.06, 0.06), rng.uniform(-0.06, 0.06),
                 rng.uniform(0, math.tau)))
        add_cards(cards, 0.62, 0.22, 0.26, 0.15)
    elif form == "pine":
        # 斜幹 + 分枝 + 平台狀針葉團（日式庭園松）
        add("cylinder", (0.04, 0, th / 2),
            (p["trunk_r"], p["trunk_r"], th / 2), bark, (0.12, 0.08, 0))
        add_branches(p["branches"], th * 0.75, 0.42, 0.018)
        for i in range(blobs):
            a = i * 2.4
            r = 0.10 + 0.17 * ((i * 37 % 10) / 10.0)
            # 扁平台（針葉團）+ 上層小團，做出松針層次
            add("ico", (math.cos(a) * r, math.sin(a) * r,
                        th + 0.05 + i * 0.075),
                (p["canopy_r"] * 0.78, p["canopy_r"] * 0.78, 0.045),
                leaf if i % 2 else leaf2)
            if detail == "full" and i % 2 == 0:
                add("ico", (math.cos(a) * r * 0.8, math.sin(a) * r * 0.8,
                            th + 0.11 + i * 0.075),
                    (p["canopy_r"] * 0.52, p["canopy_r"] * 0.52, 0.035),
                    leaf2 if i % 2 else leaf)
        add_cards(cards, 0.78, 0.28, 0.16, 0.16)
    elif form in ("fern", "herb"):
        for i in range(blobs):
            a = i * 2.39996
            tilt = 0.75 if form == "fern" else 0.35
            add("plane", (math.cos(a) * 0.16, math.sin(a) * 0.16, 0.30),
                (0.09, 0.34, 1.0), leaf,
                (tilt * math.sin(a), -tilt * math.cos(a), a))
        if form == "herb":
            for i in range(5):
                a = i * 1.7
                add("cone", (math.cos(a) * 0.10, math.sin(a) * 0.10, 0.16),
                    (0.07, 0.07, 0.16), leaf2)
    else:  # broadleaf / shrub：主幹+分枝+多層團塊+雙層葉片卡
        if th > 0.05:
            add("cone", (0, 0, th / 2),
                (p["trunk_r"] * 1.6, p["trunk_r"] * 1.6, th / 2), bark)
            add_branches(p["branches"], th, 0.34, 0.016)
        for i in range(blobs):
            a = i * 2.39996
            rr = p["canopy_r"] * rng.uniform(0.30, 0.90)
            z = th + 0.18 + rng.uniform(0, max(0.05, 0.82 - th))
            sc = p["canopy_r"] * rng.uniform(0.55, 0.88)
            # 下層深色 leaf2、上層 leaf，色階層次
            add("ico", (math.cos(a) * rr * 0.7, math.sin(a) * rr * 0.7,
                        min(0.96, z)),
                (sc, sc * rng.uniform(0.78, 1.05), sc * rng.uniform(0.62, 0.88)),
                leaf2 if z < th + 0.34 else leaf,
                (rng.uniform(0, 0.6), rng.uniform(0, 0.6),
                 rng.uniform(0, math.tau)))
        add_cards(cards, th + 0.42, p["canopy_r"] * 1.05, 0.24, 0.20)
    root.rotation_euler = (p["lean"][0], p["lean"][1], p["rotation"])
    return root



_LAST_SCATTER_STATS = {}


def scatter_planting(scene, max_forest=MAX_FOREST_DEFAULT,
                     max_leaf_cards=MAX_LEAF_CARD_OBJECTS):
    """依 scene.json 植栽/森林點位散佈程序化樹木。

    設計植栽全數放置並優先給滿葉片卡；森林點位超過上限均勻抽稀，
    葉片卡依總預算分配（8GB 防爆量）。回傳 (設計植栽數, 森林放置
    數, 是否抽稀)；卡片統計在 _LAST_SCATTER_STATS。
    """
    col = _collection("SB_植栽_可替換資產")
    for old in list(col.objects):
        bpy.data.objects.remove(old, do_unlink=True)
    planting = scene.get("planting", [])
    forest_pts, thinned = scatter_plan(scene.get("forestPoints", []),
                                       max_forest)
    per_design, per_forest, card_total = leaf_card_plan(
        len(planting), len(forest_pts), budget=max_leaf_cards)
    _LAST_SCATTER_STATS.clear()
    _LAST_SCATTER_STATS.update(
        design_cards_per_tree=per_design, forest_cards_per_tree=per_forest,
        leaf_card_objects=card_total, leaf_card_budget=int(max_leaf_cards))
    variants = {}
    far_count = [0]

    def variant(form, seed, far=False, detail="full"):
        key = (form, seed % 3, far, detail)
        if key not in variants:
            variants[key] = build_tree_variant(
                form, seed % 3, col, far=far, detail=detail)
            variants[key].hide_render = True
            variants[key].hide_viewport = True
            for ch in variants[key].children:
                ch.hide_render = True
                ch.hide_viewport = True
        return variants[key]

    def place(point, form, seed, name, card_limit, far=False,
              detail="full"):
        src = variant(form, seed, far=far, detail=detail)
        root = bpy.data.objects.new(name, None)
        col.objects.link(root)
        root.location = (point["x"], point["y"], point["z"])
        h = max(0.15, float(point.get("h", 5.0)))
        w = max(0.15, float(point.get("w", point.get("l", h * 0.6))))
        root.scale = (w, w, h)
        root.rotation_euler = (0, 0, math.radians(float(point.get("angleDeg", 0)))
                               + tree_form_params(form, seed)["rotation"])
        cards_used = 0
        for ch in src.children:
            if "_card" in ch.name:
                if cards_used >= card_limit:
                    continue
                cards_used += 1
            dup = ch.copy()  # linked duplicate：共用 mesh 資料，省記憶體
            try:
                dup.data = ch.data  # 明確共用同一 mesh（實例化）
            except Exception:
                pass
            dup.parent = root
            try:
                dup.matrix_parent_inverse = root.matrix_world.inverted()
            except Exception:
                pass
            col.objects.link(dup)
        return root

    planted = 0
    for i, pt in enumerate(planting):
        place(pt, pt.get("form", "broadleaf"), int(pt.get("id", i)),
              "Plant_%s_%s" % (pt.get("id", i), pt.get("species", "")),
              per_design)
        planted += 1
    for i, pt in enumerate(forest_pts):
        # 森林層次：距園區中心 >72m 遠樹簡化+霧化色+卡片減半，
        # 近樹保留細節；總卡片仍在預算內（遠樹只會更少）。
        dist = math.hypot(float(pt.get("x", 54)) - 54.0,
                          float(pt.get("y", 8)) - 8.0)
        far = dist > 72.0
        if far:
            far_count[0] += 1
        form = pt.get("form") or ("broadleaf" if i % 4 else "conifer")
        place(pt, form, i, "Tree_%d" % i,
              max(4, per_forest - 1) if far else per_forest,
              far=far, detail="far" if far else "forest")
    _LAST_SCATTER_STATS.update(
        far_trees=far_count[0], variant_count=len(variants))
    return planted, len(forest_pts), thinned


GRASS_PARTICLE_BUDGET = 6000  # 8GB：草粒子總量上限（跨所有草地物件）


def add_grass(scene, density=900, budget=GRASS_PARTICLE_BUDGET):
    """草地粒子頭髮（總量受 budget 控制，平均分配到各草地物件）。"""
    targets = [obj for obj in bpy.data.objects
               if obj.type == "MESH"
               and (obj.name.startswith("Lawn")
                    or material_key_for_group(obj.name) == "grass")]
    if not targets:
        return 0
    per = max(0, min(int(density), int(budget) // len(targets)))
    done = 0
    for obj in targets:
        try:
            ps = obj.modifiers.new("SB_Grass", "PARTICLE_SYSTEM").particle_system
            st = ps.settings
            st.type = "HAIR"
            st.count = per
            st.hair_length = 0.09
            st.render_type = "PATH"
            for prop, value in (("material", 1), ("use_advanced_hair", True),
                                ("child_type", "INTERPOLATED"),
                                ("child_nbr", 4),
                                ("rendered_child_count", 4),
                                ("root_radius", 0.012),
                                ("tip_radius", 0.002)):
                try:
                    setattr(st, prop, value)
                except Exception:
                    pass
            done += 1
        except Exception:
            continue
    return done



def add_flowers(scene):
    """草花散佈：花球（粉/紫/奶油色）＋草叢卡片，集合 SB_草花_可替換資產。"""
    plan = flower_scatter_plan(scene.get("objects", []))
    col = _collection("SB_草花_可替換資產")
    for old in list(col.objects):
        bpy.data.objects.remove(old, do_unlink=True)
    mats = {}
    def flower_mat(color):
        key = "SB_Flower_%02d%02d%02d" % tuple(int(c * 99) for c in color)
        if key not in mats:
            m = bpy.data.materials.new(key)
            m.use_nodes = True
            bsdf = _principled(m.node_tree)
            _in(bsdf, "Base Color").default_value = (*srgb_to_linear(color), 1.0)
            _in(bsdf, "Roughness").default_value = 0.85
            try:
                _in(bsdf, "Subsurface Weight").default_value = 0.3
            except Exception:
                pass
            mats[key] = m
        return mats[key]
    leaf = make_material("leaf")
    # 共用 mesh 的來源物件（隱藏），複製時共用資料省記憶體
    src_flower = _primitive("ico", "FlowerSrc", (0, 0, -50), (1, 1, 0.8),
                            None, col)
    src_tuft = _primitive("cone", "TuftSrc", (0, 0, -50), (1, 1, 1.6),
                          leaf, col)
    for src in (src_flower, src_tuft):
        src.hide_render = True
        src.hide_viewport = True
    # 每種花色共用一個 mesh（不再逐朵複製 mesh，8GB 省記憶體）
    flower_meshes = {}
    for i, pt in enumerate(plan):
        src = src_flower if pt["kind"] == "flower" else src_tuft
        dup = src.copy()
        dup.name = "Flower_%d" % i
        dup.location = (pt["x"], pt["y"], pt["z"] + pt["scale"] * 0.9)
        s = pt["scale"]
        dup.scale = (s, s, s * (0.8 if pt["kind"] == "flower" else 1.6))
        dup.rotation_euler = (0, 0, (i * 2.39996) % 6.283)
        dup.hide_render = False
        dup.hide_viewport = False
        if pt["kind"] == "flower":
            mat = flower_mat(pt["color"])
            if mat.name not in flower_meshes:
                mesh = src.data.copy()
                mesh.materials.clear()
                mesh.materials.append(mat)
                flower_meshes[mat.name] = mesh
            dup.data = flower_meshes[mat.name]
        else:
            dup.data = src.data
        col.objects.link(dup)
    return len(plan)


def build_water_edges(scene, style=None):
    """溪流/水池包邊：stone 石頭 / wood 木平台 / natural 自然岸。"""
    style = style or scene.get("waterEdge", {}).get("style", "stone")
    plan = water_edge_plan(scene.get("objects", []), style)
    col = _collection("SB_水岸包邊_可替換資產")
    for old in list(col.objects):
        bpy.data.objects.remove(old, do_unlink=True)
    stone = make_material("stone_wall")
    timber = make_material("timber")
    leaf = make_material("leaf")
    # 三種包邊各共用一個來源 mesh，逐件 linked duplicate（8GB）
    sources = {
        "wood": _primitive("cube", "EdgeSrcWood", (0, 0, -60),
                           (1, 1, 1), timber, col),
        "tuft": _primitive("cone", "EdgeSrcTuft", (0, 0, -60),
                           (1, 1, 1), leaf, col),
        "stone": _primitive("ico", "EdgeSrcStone", (0, 0, -60),
                            (1, 1, 1), stone, col),
    }
    for src in sources.values():
        src.hide_render = True
        src.hide_viewport = True
    for i, pt in enumerate(plan):
        if pt["kind"] == "wood":
            src, loc = sources["wood"], (pt["x"], pt["y"], pt["z"] + 0.05)
            scale, rot = (0.21, 0.30, 0.05), (0, 0, pt["rot"])
        elif pt["kind"] == "natural" and i % 2:
            src = sources["tuft"]
            loc = (pt["x"], pt["y"], pt["z"] + pt["scale"] * 0.7)
            scale = (pt["scale"], pt["scale"], pt["scale"] * 1.4)
            rot = (0, 0, pt["rot"])
        else:
            src = sources["stone"]
            loc = (pt["x"], pt["y"], pt["z"] + pt["scale"] * 0.35)
            scale = (pt["scale"], pt["scale"] * 0.8, pt["scale"] * 0.62)
            rot = (0.2, 0.1, pt["rot"])
        obj = src.copy()
        obj.name = "Edge_%d" % i
        obj.data = src.data
        obj.location = loc
        obj.scale = scale
        obj.rotation_euler = rot
        obj.hide_render = False
        obj.hide_viewport = False
        col.objects.link(obj)
    return len(plan), style


def setup_interior(scene):
    """餐廳/大廳/宴會廳家具（程序化低面數，可整組移動/替換）＋暖光。"""
    plan = interior_furniture_plan()
    col = _collection("SB_室內家具_可替換資產")
    for old in list(col.objects):
        bpy.data.objects.remove(old, do_unlink=True)
    timber = make_material("timber")
    stone = make_material("stone")
    fabric = bpy.data.materials.get("SB_Fabric") or bpy.data.materials.new("SB_Fabric")
    fabric.use_nodes = True
    fb = _principled(fabric.node_tree)
    _in(fb, "Base Color").default_value = (*srgb_to_linear((0.62, 0.58, 0.50)), 1.0)
    _in(fb, "Roughness").default_value = 0.95
    leaf = make_material("leaf")
    for i, item in enumerate(plan):
        x, y, z, r = item["x"], item["y"], item["z"], item["rot"]
        kind = item["kind"]
        def box(dx, dy, dz, sx, sy, sz, mat):
            ca, sa = math.cos(r), math.sin(r)
            return _primitive("cube", "Furn_%d" % i,
                              (x + dx * ca - dy * sa, y + dx * sa + dy * ca, z + dz),
                              (sx, sy, sz), mat, col, (0, 0, r))
        if kind == "counter":
            box(0, 0, 0.55, 2.6, 0.45, 0.55, timber)
            box(0, 0, 1.13, 2.8, 0.55, 0.05, stone)
        elif kind == "sofa":
            box(0, 0, 0.28, 1.5, 0.55, 0.28, fabric)
            box(0, -0.48, 0.62, 1.5, 0.14, 0.42, fabric)
            box(-1.42, 0, 0.45, 0.14, 0.55, 0.45, fabric)
            box(1.42, 0, 0.45, 0.14, 0.55, 0.45, fabric)
        elif kind == "table_low":
            box(0, 0, 0.36, 0.9, 0.45, 0.04, timber)
            box(0, 0, 0.17, 0.8, 0.36, 0.17, stone)
        elif kind == "planter":
            _primitive("cylinder", "Furn_%d" % i, (x, y, z + 0.35),
                       (0.42, 0.42, 0.35), stone, col)
            _primitive("ico", "Furn_%d" % i, (x, y, z + 1.05),
                       (0.55, 0.55, 0.48), leaf, col)
        elif kind == "round_table":
            _primitive("cylinder", "Furn_%d" % i, (x, y, z + 0.74),
                       (0.95, 0.95, 0.04), timber, col)
            _primitive("cylinder", "Furn_%d" % i, (x, y, z + 0.37),
                       (0.09, 0.09, 0.37), stone, col)
            for k in range(6):
                a = k * 1.047
                box(math.cos(a) * 1.35, math.sin(a) * 1.35, 0.24,
                    0.24, 0.24, 0.24, fabric)
        elif kind == "dining_set":
            box(0, 0, 0.74, 0.75, 0.75, 0.04, timber)
            box(0, 0, 0.36, 0.08, 0.08, 0.36, stone)
            for dx, dy in ((-1.05, 0), (1.05, 0), (0, -1.05), (0, 1.05)):
                box(dx, dy, 0.24, 0.24, 0.24, 0.24, fabric)
                box(dx * 1.18, dy * 1.18, 0.55, 0.24 if dx else 0.05,
                    0.05 if dx else 0.24, 0.35, timber)
    # 室內暖光（大廳/餐廳各一盞面光）
    for name, loc, size in (("SB_LobbyLight", (64.5, 2, 7.5), 8),
                            ("SB_DiningLight", (100, -11, 3.2), 8),
                            ("SB_HallLight", (58, 0, 7.2), 10)):
        data = bpy.data.lights.get(name) or bpy.data.lights.new(name, "AREA")
        data.energy = 180
        data.color = (1.0, 0.80, 0.58)
        data.size = size
        obj = bpy.data.objects.get(name)
        if obj is None:
            obj = bpy.data.objects.new(name, data)
            col.objects.link(obj)
        obj.location = loc
        obj.rotation_euler = (0, 0, 0)
    return len(plan)


def add_people(scene):
    """簡易人物替換資產（站立/坐姿，放在步道與池畔物件旁）。"""
    people = scene.get("people", {})
    if not people.get("enabled", True):
        return 0
    count = int(people.get("count", 6))
    col = _collection("SB_人物_可替換資產")
    for old in list(col.objects):
        bpy.data.objects.remove(old, do_unlink=True)
    anchors = [o for o in scene.get("objects", [])
               if o.get("type") in ("road", "curve", "pond", "deck", "seat")]
    if not anchors:
        anchors = [{"x": 24, "y": -19, "z": 0.4}]  # V36：Blender 座標
    # V36 人物不再粉彩素模：深色低飽和衣著、上衣/褲/鞋/髮分件、膚色
    clothes = [(0.12, 0.22, 0.24), (0.34, 0.20, 0.14), (0.15, 0.20, 0.30),
               (0.38, 0.34, 0.27), (0.30, 0.16, 0.14), (0.18, 0.26, 0.19)]
    pants = [(0.16, 0.17, 0.20), (0.30, 0.26, 0.20), (0.20, 0.22, 0.28),
             (0.36, 0.32, 0.26)]
    def _pmat(name, srgb, rough=0.9):
        m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
        m.use_nodes = True
        b = _principled(m.node_tree)
        _in(b, "Base Color").default_value = (*srgb_to_linear(srgb), 1)
        _in(b, "Roughness").default_value = rough
        return m
    skin = _pmat("SB_Skin", (0.72, 0.54, 0.42), 0.65)
    hair_m = _pmat("SB_Hair", (0.10, 0.08, 0.07), 0.8)
    shoe_m = _pmat("SB_Shoe", (0.12, 0.11, 0.10), 0.7)
    shadow_m = _pmat("SB_ContactShadow", (0.08, 0.09, 0.08), 1.0)
    rng = random.Random(42)
    for i in range(count):
        a = anchors[i % len(anchors)]
        # V36 站位沿錨點分散，不再全擠在畫面中央
        x = a["x"] + (i - count / 2.0) * 1.6 + rng.uniform(-0.5, 0.5)
        y = a["y"] + rng.uniform(-0.8, 0.8)
        z = float(a.get("z", 0.0))
        child = (i % 5 == 4)
        h = 1.15 if child else rng.uniform(1.58, 1.78)
        root = bpy.data.objects.new("Person_%d" % i, None)
        col.objects.link(root)
        root.location = (x, y, z)
        root.rotation_euler = (0, 0, rng.uniform(0, math.tau))
        mat = bpy.data.materials.new("SB_Person_%d" % i)
        mat.use_nodes = True
        bsdf = _principled(mat.node_tree)
        _in(bsdf, "Base Color").default_value = (*srgb_to_linear(clothes[i % len(clothes)]), 1)
        _in(bsdf, "Roughness").default_value = 0.85
        pant_m = _pmat("SB_Pants_%d" % i, pants[i % len(pants)])
        sit = (a.get("type") == "seat")
        leg_h = h * (0.30 if sit else 0.48)
        for sx in (-0.09, 0.09):
            leg = _primitive("cylinder", root.name + "_leg",
                             (sx, 0, leg_h / 2), (0.06, 0.06, leg_h / 2),
                             pant_m, col)
            leg.parent = root
            shoe = _primitive("cube", root.name + "_shoe",
                              (sx, 0.05, 0.035), (0.055, 0.13, 0.035),
                              shoe_m, col)
            shoe.parent = root
        # 接地接觸陰影（薄圓盤，正式圖人物不再浮貼）
        disc = _primitive("cylinder", root.name + "_shadow",
                          (0, 0, 0.012), (0.34, 0.34, 0.012),
                          shadow_m, col)
        disc.parent = root
        torso = _primitive("cylinder", root.name + "_torso",
                           (0, 0, leg_h + h * 0.19), (0.16, 0.11, h * 0.19),
                           mat, col)
        torso.parent = root
        head = _primitive("uv", root.name + "_head",
                          (0, 0, leg_h + h * 0.46), (0.105, 0.105, 0.125),
                          skin, col)
        head.parent = root
        hair = _primitive("uv", root.name + "_hair",
                          (0, -0.018, leg_h + h * 0.485),
                          (0.112, 0.112, 0.105), hair_m, col)
        hair.parent = root
        for sx in (-0.21, 0.21):
            arm = _primitive("cylinder", root.name + "_arm",
                             (sx, 0, leg_h + h * 0.20), (0.04, 0.04, h * 0.17),
                             mat, col, (0.12, sx * 0.6, 0))
            arm.parent = root
        if i % 4 == 1 and not sit:
            # 牽狗人物（寵物友善）：簡易低面數狗 + 牽繩，可替換資產
            dog_mat = bpy.data.materials.get("SB_Dog") or bpy.data.materials.new("SB_Dog")
            dog_mat.use_nodes = True
            db = _principled(dog_mat.node_tree)
            _in(db, "Base Color").default_value = (*srgb_to_linear((0.55, 0.40, 0.26)), 1.0)
            _in(db, "Roughness").default_value = 0.95
            body = _primitive("uv", root.name + "_dog_body", (0.55, 0.35, 0.34),
                              (0.34, 0.16, 0.17), dog_mat, col)
            body.parent = root
            head_d = _primitive("uv", root.name + "_dog_head", (0.92, 0.35, 0.48),
                                (0.13, 0.11, 0.12), dog_mat, col)
            head_d.parent = root
            for dx, dy in ((0.32, 0.24), (0.32, 0.46), (0.78, 0.24), (0.78, 0.46)):
                leg_d = _primitive("cylinder", root.name + "_dog_leg",
                                   (dx, dy, 0.14), (0.035, 0.035, 0.14),
                                   dog_mat, col)
                leg_d.parent = root
            tail = _primitive("cylinder", root.name + "_dog_tail",
                              (0.18, 0.35, 0.48), (0.03, 0.03, 0.16),
                              dog_mat, col, (0.9, 0, 0))
            tail.parent = root
            leash = _primitive("cylinder", root.name + "_leash",
                               (0.62, 0.30, 0.72), (0.008, 0.008, 0.42),
                               make_material("metal"), col, (0.5, -0.9, 0))
            leash.parent = root
    return count


def setup_camera(scene, tour=True):
    """同步目前鏡頭；tour=True 時建立 14 鏡頭巡覽 keyframe 動畫。"""
    cam_data = bpy.data.cameras.get("SB_Camera") or bpy.data.cameras.new("SB_Camera")
    cam = bpy.data.objects.get("SB_Camera")
    if cam is None:
        cam = bpy.data.objects.new("SB_Camera", cam_data)
        bpy.context.scene.collection.objects.link(cam)
    bpy.context.scene.camera = cam
    cam_data.clip_start = 0.1
    cam_data.clip_end = 1200.0
    try:
        cam_data.dof.use_dof = True  # V30 正式圖景深（焦點=目前鏡頭目標距離）
        cam_data.dof.aperture_fstop = 8.0
    except Exception:
        pass

    def aim(loc, target):
        from mathutils import Vector
        direction = Vector(target) - Vector(loc)
        cam.location = loc
        cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()

    current = camera_from_pose(scene.get("camera", {}).get("current", {}))
    aim(current["location"], current["target"])
    try:
        import math as _m
        cam_data.dof.focus_distance=max(2.0,_m.dist(current["location"],current["target"]))
    except Exception: pass
    cam_data.lens = current["focal_mm"]
    if not tour:
        return cam, 1
    cam26 = scene.get("camera", {})
    shots = cam26.get("customRoute") or cam26.get("tour14") or cam26.get("tour11", [])
    if not shots:
        return cam, 1
    fps = 24
    plan = tour_keyframes(shots, fps=fps, loop=True)
    sc = bpy.context.scene
    sc.frame_start = 1
    sc.frame_end = plan["end_frame"]
    sc.render.fps = fps
    if cam.animation_data:
        cam.animation_data_clear()
    for kf in plan["keyframes"]:
        sc.frame_set(kf["frame"])
        c = kf["camera"]
        aim(c["location"], c["target"])
        cam_data.lens = c["focal_mm"]
        cam.keyframe_insert("location", frame=kf["frame"])
        cam.keyframe_insert("rotation_euler", frame=kf["frame"])
        cam_data.keyframe_insert("lens", frame=kf["frame"])
    # 平滑插值（相容舊版 action.fcurves 與 4.4+/5.x 分層 Action）
    def _smooth(fcurves):
        for fc in fcurves:
            for kp in fc.keyframe_points:
                try:
                    kp.interpolation = "BEZIER"
                    kp.handle_left_type = kp.handle_right_type = "AUTO_CLAMPED"
                except Exception:
                    pass
    try:
        action = cam.animation_data.action
        if hasattr(action, "fcurves"):
            _smooth(action.fcurves)
        else:
            for layer in action.layers:
                for strip in layer.strips:
                    bag = getattr(strip, "channelbag", None)
                    if bag is not None:
                        _smooth(bag.fcurves)
    except Exception as e:
        _warn("巡覽插值平滑略過（不影響鏡頭）：%s" % e)
    sc.frame_set(1)
    return cam, plan["end_frame"]


def setup_render(scene, engine="CYCLES", resolution="1080p", preview=False,
                 samples=128):
    sc = bpy.context.scene
    w, h = resolution_preset(resolution, preview)
    sc.render.resolution_x = w
    sc.render.resolution_y = h
    sc.render.resolution_percentage = 100
    # view transform / look 的 enum identifier 語言無關，但版本間清單
    # 不同；以可用清單挑選，挑不到就保留 Blender 預設，不中斷。
    _set_enum(sc.view_settings, "view_transform",
              ["AgX", "Filmic", "Standard"])
    try:
        if current_light_preset() is None and sc.view_settings.exposure < 0.1:
            sc.view_settings.exposure = DAY_PREVIEW["exposure"]
    except Exception:
        pass
    _set_enum(sc.view_settings, "look",
              ["Medium Contrast", "AgX - Medium Contrast",
               "Medium High Contrast", "None"])
    if engine == "EEVEE":
        if _set_enum(sc.render, "engine",
                     ["BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"]) is None:
            _warn("找不到 Eevee 引擎，保留目前引擎")
        # Eevee 接觸陰影/體積：raytracing 反射（水面倒影）+ 陰影
        # 步數拉高讓格柵/樹冠陰影落地；屬性不存在就略過（版本差異）。
        for prop, value in (("taa_render_samples", 16 if preview else 64),
                            ("use_shadow", True), ("use_shadows", True),
                            ("use_raytracing", True),
                            ("shadow_ray_count", 2),
                            ("shadow_step_count", 8),
                            ("use_volumetric_lights", True),
                            ("use_volumetric_shadows", True),
                            ("volumetric_start", 0.1),
                            ("volumetric_end", 220.0),
                            ("volumetric_samples", 32 if preview else 64)):
            try:
                setattr(sc.eevee, prop, value)
            except Exception:
                pass
    else:
        if _set_enum(sc.render, "engine", ["CYCLES"]) is None:
            _warn("找不到 Cycles 引擎，保留目前引擎")
            return w, h
        try:
            sc.cycles.samples = 32 if preview else int(samples)
            sc.cycles.use_denoising = True
        except Exception as e:
            _warn("Cycles 取樣設定略過：%s" % e)
        # 8GB 光路預算：反彈封頂、關焦散、自適應取樣，畫質/速度平衡
        for prop, value in (
                ("use_adaptive_sampling", True),
                ("adaptive_threshold", 0.03 if preview else 0.01),
                ("max_bounces", 6), ("diffuse_bounces", 3),
                ("glossy_bounces", 3), ("transmission_bounces", 4),
                ("volume_bounces", 1), ("transparent_max_bounces", 6),
                ("caustics_reflective", False),
                ("caustics_refractive", False),
                ("use_light_tree", True),
                ("sample_clamp_indirect", 8.0)):
            try:
                setattr(sc.cycles, prop, value)
            except Exception:
                pass
        _set_enum(sc.cycles, "denoiser",
                  ["OPENIMAGEDENOISE", "OPTIX"])
        # V36：headless 背景算圖（VM/批次）強制 CPU，get_devices 在
        # 無 GPU 環境會觸發 EGL abort；GUI（Mac/Windows）才用 GPU。
        if getattr(getattr(bpy, "app", None), "background", False):
            try:
                sc.cycles.device = "CPU"
            except Exception:
                pass
            return w, h
        try:
            sc.cycles.device = "GPU"
        except Exception:
            pass
        # Apple Silicon Metal GPU（失敗時退回 CPU，不中斷）
        try:
            prefs = bpy.context.preferences.addons["cycles"].preferences
            _set_enum(prefs, "compute_device_type",
                      ["METAL", "OPTIX", "CUDA", "HIP", "ONEAPI", "CPU"])
            prefs.get_devices()
            for dev in prefs.devices:
                dev.use = True
        except Exception:
            try:
                sc.cycles.device = "CPU"
            except Exception:
                pass
    return w, h


def import_package(scene_path, max_forest=MAX_FOREST_DEFAULT,
                   max_leaf_cards=MAX_LEAF_CARD_OBJECTS):
    """一鍵匯入：幾何 + 材質 + 天空燈光 + 植栽 + 草 + 人物 + 鏡頭。

    分段容錯（fix1）：讀取場景包與幾何匯入失敗才整體失敗；之後
    材質/天空燈光/植栽/草地/草花/包邊/室內/人物/渲染/鏡頭任一段
    失敗只記錄在回傳的 errors 清單（含段名），其餘段照常完成，
    已匯入的幾何不會被回滾。
    """
    del _WARNINGS[:]
    scene, folder = load_scene_package(scene_path)
    glb = os.path.join(folder, scene.get("geometry", {}).get("glb", "site.glb"))
    dae = os.path.join(folder, scene.get("geometry", {}).get("dae", "site.dae"))
    if os.path.exists(glb):
        bpy.ops.import_scene.gltf(filepath=glb)
    elif os.path.exists(dae):
        bpy.ops.wm.collada_import(filepath=dae)
    else:
        raise FileNotFoundError("場景包缺少 site.glb / site.dae")

    info = {"materials": 0, "planted": 0, "forest": 0, "thinned": False,
            "grass": 0, "flowers": 0, "water_edge": 0,
            "water_edge_style": "stone", "interior": 0, "people": 0, "steam": 0,
            "end_frame": 1, "errors": [], "warnings": _WARNINGS,
            "light_preset": None, "leaf_card_objects": 0}

    def stage(name, fn):
        try:
            return fn()
        except Exception as e:
            msg = "%s失敗：%s" % (name, e)
            info["errors"].append(msg)
            _warn(msg)
            return None

    def _hide_points():
        # 隱藏 GLB 內的點位空節點（植栽改由程序化散佈呈現）
        # V36：GLB 內建 Forest_Near/Forest_Outer 是菱形團塊樹幾何，
        # 與散佈樹疊在一起就是使用者看到的菱形樹；散佈已依
        # forestPoints 重建，內建幾何必須隱藏（不刪，可手動開回）。
        # Design_tree_* 同理（設計植栽已由 scatter 重建）。
        replaced = ("Forest_Near", "Forest_Outer",
                    "Design_tree_leaf", "Design_tree_wood")
        hidden = 0
        for obj in bpy.data.objects:
            if obj.name.startswith(("Forest_Points", "Planting_Points")) or \
                    obj.name.split(".")[0] in replaced or \
                    (obj.type == "EMPTY"
                     and obj.name.startswith(("Tree_", "Plant_"))):
                obj.hide_render = True
                obj.hide_viewport = True
                hidden += 1
        info["hidden_replaced_geometry"] = hidden
    stage("隱藏點位節點", _hide_points)

    result = stage("套用材質", apply_materials)
    if result is not None:
        info["materials"] = result
    stage("天空與燈光", lambda: setup_world(scene))

    def _planting():
        planted, forest, thinned = scatter_planting(
            scene, max_forest=max_forest, max_leaf_cards=max_leaf_cards)
        info.update(planted=planted, forest=forest, thinned=thinned,
                    leaf_card_objects=_LAST_SCATTER_STATS.get(
                        "leaf_card_objects", 0))
    stage("植栽散佈", _planting)

    result = stage("草地粒子", lambda: add_grass(scene))
    if result is not None:
        info["grass"] = result
    result = stage("草花散佈", lambda: add_flowers(scene))
    if result is not None:
        info["flowers"] = result

    def _edges():
        count, style = build_water_edges(scene)
        info.update(water_edge=count, water_edge_style=style)
    stage("水岸包邊", _edges)

    result = stage("池面蒸氣", lambda: build_steam(scene))
    if result is not None:
        info["steam"] = result

    result = stage("室內家具", lambda: setup_interior(scene))
    if result is not None:
        info["interior"] = result
    result = stage("人物", lambda: add_people(scene))
    if result is not None:
        info["people"] = result

    def _light_finish():
        preset = current_light_preset()
        if preset in LIGHT_PRESETS:
            apply_light_preset(preset)
        info["light_preset"] = preset or "scene"
    stage("光影預設", _light_finish)

    render_cfg = scene.get("render", {})
    stage("渲染設定", lambda: setup_render(
        scene, engine=render_cfg.get("engine", "CYCLES"),
        resolution=render_cfg.get("resolution", "1080p"),
        preview=bool(render_cfg.get("preview", False)),
        samples=int(render_cfg.get("samples", 128))))

    def _camera():
        _, end_frame = setup_camera(scene, tour=True)
        info["end_frame"] = end_frame
    stage("鏡頭巡覽", _camera)

    try:
        bpy.context.scene["sunlight_scene"] = json.dumps(
            {"format": scene.get("format"),
             "exportedAt": scene.get("exportedAt")})
    except Exception:
        pass
    return info


def render_still(output_path, preview=False):
    sc = bpy.context.scene
    if _SAFETY_PENDING[0]:
        # fix4：apply_light_preset 後未經保底就直接出圖 -> 先自動保底，
        # 避免黑圖（render_still_safe 已先保底時旗標已清，不會重跑）。
        try:
            ensure_render_safety(
                preview=preview,
                engine="CYCLES" if sc.render.engine == "CYCLES" else "EEVEE")
        finally:
            _SAFETY_PENDING[0] = False
            _IN_RENDER_SAFETY[0] = False
    _set_enum(sc.render.image_settings, "file_format", ["PNG"])
    sc.render.filepath = output_path
    bpy.ops.render.render(write_still=True)
    return output_path


def render_animation(output_path):
    """iPad 相容 MP4（H.264 / MPEG4 容器、24fps）。"""
    sc = bpy.context.scene
    _set_enum(sc.render.image_settings, "file_format", ["FFMPEG"])
    _set_enum(sc.render.ffmpeg, "format", ["MPEG4"])
    _set_enum(sc.render.ffmpeg, "codec", ["H264"])
    _set_enum(sc.render.ffmpeg, "constant_rate_factor", ["MEDIUM"])
    sc.render.ffmpeg.gopsize = 24
    try:
        _set_enum(sc.render.ffmpeg, "audio_codec", ["NONE"])
    except Exception:
        pass
    sc.render.filepath = output_path
    try: ensure_render_safety(preview=False)
    except Exception: pass
    bpy.ops.render.render(animation=True)
    return output_path


# ============================================================
# N 面板介面（繁體中文，不需輸入程式碼）
# ============================================================

if bpy is not None:
    from bpy.props import (StringProperty, EnumProperty, BoolProperty,
                           IntProperty)
    from bpy_extras.io_utils import ImportHelper

    class SB_Properties(bpy.types.PropertyGroup):
        scene_path: StringProperty(name="場景包 scene.json", subtype="FILE_PATH")
        engine: EnumProperty(name="渲染引擎", items=[
            ("CYCLES", "Cycles 高品質", "路徑追蹤，畢展正式出圖"),
            ("EEVEE", "Eevee 即時", "快速預覽")], default="CYCLES")
        resolution: EnumProperty(name="解析度", items=[
            ("1080p", "1080p", "1920×1080"),
            ("2K", "2K", "2560×1440"),
            ("4K", "4K", "3840×2160")], default="1080p")
        preview: BoolProperty(name="低解析度試算", default=False)
        samples: IntProperty(name="Cycles 取樣", default=128, min=8, max=1024)
        max_forest: IntProperty(name="森林散佈上限（8GB 建議 ≤700）",
                                default=700, min=0, max=1200)
        max_leaf_cards: IntProperty(name="葉片卡總預算（8GB 建議 ≤3500）",
                                    default=3500, min=0, max=8000)
        water_edge: EnumProperty(name="溪流包邊", items=[
            ("stone", "石頭包邊", "不規則塊石沿岸"),
            ("wood", "木平台包邊", "等距木板平台邊"),
            ("natural", "自然岸", "草叢與小石疏置")], default="stone")
        output_dir: StringProperty(name="輸出資料夾", subtype="DIR_PATH",
                                   default="//render/")

    class SB_OT_import(bpy.types.Operator, ImportHelper):
        bl_idname = "sunlight.import_package"
        bl_label = "匯入場景包（一鍵）"
        filename_ext = ".json"
        filter_glob: StringProperty(default="*.json", options={"HIDDEN"})

        def execute(self, context):
            props = context.scene.sunlight
            path = self.filepath or props.scene_path
            if not path:
                self.report({"ERROR"}, "請先選擇場景包的 scene.json")
                return {"CANCELLED"}
            props.scene_path = path
            try:
                info = import_package(bpy.path.abspath(path),
                                      max_forest=props.max_forest,
                                      max_leaf_cards=props.max_leaf_cards)
            except Exception as e:
                self.report({"ERROR"}, "匯入失敗：" + str(e))
                return {"CANCELLED"}
            self.report({"INFO"}, "匯入完成：材質 %d、設計植栽 %d、森林 %d、"
                        "人物 %d、動畫 %d 格" % (info["materials"], info["planted"],
                        info["forest"], info["people"], info["end_frame"]))
            if info.get("errors"):
                self.report({"WARNING"},
                            "部分階段失敗（其餘已完成）：" +
                            "；".join(info["errors"]))
            return {"FINISHED"}

    class SB_OT_materials(bpy.types.Operator):
        bl_idname = "sunlight.apply_materials"
        bl_label = "重新套用 PBR 材質"

        def execute(self, context):
            try:
                n = apply_materials()
            except Exception as e:
                self.report({"ERROR"}, "套用材質失敗：" + str(e))
                return {"CANCELLED"}
            self.report({"INFO"}, "已套用材質到 %d 個物件" % n)
            return {"FINISHED"}

    class SB_OT_plant(bpy.types.Operator):
        bl_idname = "sunlight.plant"
        bl_label = "重新散佈植栽／草花／包邊／室內／人物"

        def execute(self, context):
            props = context.scene.sunlight
            if not props.scene_path:
                self.report({"ERROR"}, "請先匯入場景包")
                return {"CANCELLED"}
            scene, _ = load_scene_package(bpy.path.abspath(props.scene_path))
            errors = []
            planted = forest = flowers = edge = 0
            thinned = False
            style = props.water_edge

            def _stage(name, fn):
                try:
                    return fn()
                except Exception as e:
                    errors.append("%s失敗：%s" % (name, e))
                    return None

            result = _stage("植栽散佈", lambda: scatter_planting(
                scene, max_forest=props.max_forest,
                max_leaf_cards=props.max_leaf_cards))
            if result is not None:
                planted, forest, thinned = result
            _stage("草地粒子", lambda: add_grass(scene))
            result = _stage("草花散佈", lambda: add_flowers(scene))
            if result is not None:
                flowers = result
            result = _stage("水岸包邊", lambda: build_water_edges(
                scene, style=props.water_edge))
            if result is not None:
                edge, style = result
            _stage("室內家具", lambda: setup_interior(scene))
            _stage("人物", lambda: add_people(scene))
            self.report({"INFO"}, "植栽 %d、森林 %d、草花 %d、包邊 %d（%s）%s" %
                        (planted, forest, flowers, edge, style,
                         "（已抽稀）" if thinned else ""))
            if errors:
                self.report({"WARNING"},
                            "部分階段失敗（其餘已完成）：" + "；".join(errors))
            return {"FINISHED"}

    class SB_OT_camera(bpy.types.Operator):
        bl_idname = "sunlight.setup_camera"
        bl_label = "同步鏡頭／14 鏡頭巡覽"

        def execute(self, context):
            props = context.scene.sunlight
            if not props.scene_path:
                self.report({"ERROR"}, "請先匯入場景包")
                return {"CANCELLED"}
            scene, _ = load_scene_package(bpy.path.abspath(props.scene_path))
            errors = []
            try:
                setup_world(scene)
            except Exception as e:
                errors.append("天空與燈光失敗：" + str(e))
            try:
                _, end = setup_camera(scene, tour=True)
            except Exception as e:
                self.report({"ERROR"}, "鏡頭同步失敗：" + str(e))
                return {"CANCELLED"}
            self.report({"INFO"}, "鏡頭已同步，巡覽共 %d 格" % end)
            if errors:
                self.report({"WARNING"}, "；".join(errors))
            return {"FINISHED"}

    class SB_OT_day_preview(bpy.types.Operator):
        bl_idname = "sunlight.day_preview"
        bl_label = "白天清新（上午10點）"

        def execute(self, context):
            try:
                apply_light_preset("day")
            except Exception as e:
                self.report({"ERROR"}, "白天清新失敗：" + str(e))
                return {"CANCELLED"}
            self.report({"INFO"}, "已套用白天清新，重新出圖即可，不需重匯")
            return {"FINISHED"}

    class SB_OT_light_afternoon(bpy.types.Operator):
        bl_idname = "sunlight.light_afternoon"
        bl_label = "午後暖陽（15:30）"

        def execute(self, context):
            try:
                apply_light_preset("afternoon")
            except Exception as e:
                self.report({"ERROR"}, "午後暖陽失敗：" + str(e))
                return {"CANCELLED"}
            self.report({"INFO"}, "已套用午後暖陽（暖色低角度太陽＋景觀燈半開）")
            return {"FINISHED"}

    class SB_OT_light_dusk(bpy.types.Operator):
        bl_idname = "sunlight.light_dusk"
        bl_label = "黃昏燈火（17:40）"

        def execute(self, context):
            try:
                apply_light_preset("dusk")
            except Exception as e:
                self.report({"ERROR"}, "黃昏燈火失敗：" + str(e))
                return {"CANCELLED"}
            self.report({"INFO"}, "已套用黃昏燈火（保留天空餘光，暖燈全開＋蒸氣霧）")
            return {"FINISHED"}

    class SB_OT_aerial(bpy.types.Operator):
        bl_idname = "sunlight.camera_aerial"
        bl_label = "鏡頭移到園區鳥瞰"

        def execute(self, context):
            try:
                move_camera_aerial()
            except Exception as e:
                self.report({"ERROR"}, str(e))
                return {"CANCELLED"}
            self.report({"INFO"}, "鏡頭已移到園區鳥瞰（巡覽動畫已清除，"
                        "需要時按同步鏡頭重建）")
            return {"FINISHED"}

    class SB_OT_render_still(bpy.types.Operator):
        bl_idname = "sunlight.render_still"
        bl_label = "快速預覽出圖（Eevee／目前設定）"

        def execute(self, context):
            props = context.scene.sunlight
            scene = {}
            if props.scene_path:
                scene, _ = load_scene_package(bpy.path.abspath(props.scene_path))
            try:
                setup_render(scene, engine=props.engine,
                             resolution=props.resolution,
                             preview=props.preview, samples=props.samples)
                out = os.path.join(bpy.path.abspath(props.output_dir),
                                   "sunlight_preview.png" if props.preview
                                   else "sunlight_still.png")
                os.makedirs(os.path.dirname(out), exist_ok=True)
                # fix3 保底出圖：全檢查修正後才渲染，過暗自動重出；
                # 目前預設（含黃昏）不被舊場景時間覆寫
                bright, fixes, retried = render_still_safe(
                    out, preview=props.preview, engine=props.engine)
                if fixes:
                    self.report({"WARNING"}, "保底修正：" + "；".join(fixes))
                if bright is not None and bright < 0.05:
                    self.report({"WARNING"}, "重出後亮度仍低（%.3f），"
                                "請截圖面板出圖檢查清單回報" % bright)
            except Exception as e:
                self.report({"ERROR"}, "出圖失敗：" + str(e))
                return {"CANCELLED"}
            self.report({"INFO"}, "已輸出 " + out)
            return {"FINISHED"}

    class SB_OT_render_realistic(bpy.types.Operator):
        bl_idname = "sunlight.render_realistic"
        bl_label = "正式寫實圖（Cycles 1080p）"

        def execute(self, context):
            # V30 一鍵正式圖：Cycles 1080p/128 取樣+降噪+保底檢查。
            # 與 Eevee 快速預覽差異：光線追蹤陰影/反射/AO 真實，
            # 牆面屋頂不過曝、樹冠層次與水面倒影接近照片；
            # 8GB 約數分鐘，關 Photoshop/AutoCAD 再跑。
            props = context.scene.sunlight
            scene = {}
            if props.scene_path:
                scene, _ = load_scene_package(bpy.path.abspath(props.scene_path))
            try:
                props.engine = "CYCLES"
                props.preview = False
                props.resolution = "1080p"
                if props.samples < 128:
                    props.samples = 128
                setup_render(scene, engine="CYCLES",
                             resolution="1080p",
                             preview=False, samples=props.samples)
                out = os.path.join(bpy.path.abspath(props.output_dir),
                                   "sunlight_realistic.png")
                os.makedirs(os.path.dirname(out), exist_ok=True)
                bright, fixes, retried = render_still_safe(
                    out, preview=False, engine="CYCLES")
                if fixes:
                    self.report({"WARNING"}, "保底修正：" + "；".join(fixes))
            except Exception as e:
                self.report({"ERROR"}, "正式寫實圖失敗：" + str(e))
                return {"CANCELLED"}
            self.report({"INFO"}, "已輸出正式寫實圖 " + out)
            return {"FINISHED"}

    class SB_OT_render_anim(bpy.types.Operator):
        bl_idname = "sunlight.render_animation"
        bl_label = "輸出巡覽動畫（MP4）"

        def execute(self, context):
            props = context.scene.sunlight
            scene = {}
            if props.scene_path:
                scene, _ = load_scene_package(bpy.path.abspath(props.scene_path))
            try:
                setup_render(scene, engine=props.engine,
                             resolution=props.resolution,
                             preview=props.preview, samples=props.samples)
                out = os.path.join(bpy.path.abspath(props.output_dir),
                                   "sunlight_tour.mp4")
                os.makedirs(os.path.dirname(out), exist_ok=True)
                ensure_render_safety(preview=props.preview,
                                     engine=props.engine)
                render_animation(out)
            except Exception as e:
                self.report({"ERROR"}, "輸出動畫失敗：" + str(e))
                return {"CANCELLED"}
            self.report({"INFO"}, "已輸出 " + out)
            return {"FINISHED"}

    class SB_PT_panel(bpy.types.Panel):
        bl_label = "日光之湯－森林之浴"
        bl_idname = "SB_PT_panel"
        bl_space_type = "VIEW_3D"
        bl_region_type = "UI"
        bl_category = "日光之湯"

        def draw(self, context):
            layout = self.layout
            props = context.scene.sunlight
            layout.label(text="Sunlight-Builder V35（互動提案＋植栽紋理＋保底）", icon="LIGHT_SUN")
            layout.prop(props, "scene_path")
            layout.operator("sunlight.import_package", icon="IMPORT")
            row = layout.row(align=True)
            row.operator("sunlight.apply_materials")
            row.operator("sunlight.plant")
            layout.operator("sunlight.setup_camera", icon="CAMERA_DATA")
            layout.label(text="光影預設（一鍵切換，不需重匯）：")
            row = layout.row(align=True)
            row.operator("sunlight.day_preview", icon="LIGHT_SUN")
            row.operator("sunlight.light_afternoon", icon="LIGHT_SUN")
            row.operator("sunlight.light_dusk", icon="LIGHT_POINT")
            layout.operator("sunlight.camera_aerial", icon="CAMERA_DATA")
            # 出圖前檢查清單（fix3：含太陽/世界/曝光/體積/鏡頭位置）
            cam = context.scene.camera
            layout.label(text="檢查：鏡頭 %s｜引擎 %s｜%s" % (
                cam.name if cam else "（無）", props.engine,
                "試算" if props.preview else "正式"))
            check = _LAST_RENDER_CHECK[0]
            if check:
                layout.label(text="太陽 %.2f｜世界 %.2f｜曝光 %.2f｜體積 %s" % (
                    check["sunEnergy"], check["worldStrength"],
                    check["exposure"], check["volume"]))
                layout.label(text="鏡頭位置 %s｜預設 %s" % (
                    check["cameraLocation"], check["preset"]))
                for fix in _LAST_RENDER_FIXES[0][:6]:
                    layout.label(text="保底修正：" + fix, icon="ERROR")
            else:
                layout.label(text="出圖時自動保底檢查，修正會列在這裡")
            layout.label(text="輸出：%s" % props.output_dir)
            layout.separator()
            layout.prop(props, "engine")
            layout.prop(props, "resolution")
            layout.prop(props, "preview")
            layout.prop(props, "samples")
            layout.prop(props, "max_forest")
            layout.prop(props, "max_leaf_cards")
            layout.label(text="8GB：森林 ≤700、葉片卡 ≤3500，"
                              "先 Eevee 試算再 Cycles 正式")
            layout.prop(props, "water_edge")
            layout.prop(props, "output_dir")
            layout.operator("sunlight.render_still", icon="RENDER_STILL")
            layout.operator("sunlight.render_realistic", icon="RENDER_STILL")
            layout.label(text="Eevee=快速預覽（構圖）；正式寫實圖=Cycles，陰影反射接近照片，約數分鐘")
            layout.operator("sunlight.render_animation", icon="RENDER_ANIMATION")
            layout.label(text="植栽/人物在 SB_ 集合，可換高精度資產")

    CLASSES = (SB_Properties, SB_OT_import, SB_OT_materials, SB_OT_plant,
               SB_OT_camera, SB_OT_day_preview, SB_OT_light_afternoon,
               SB_OT_light_dusk, SB_OT_aerial,
               SB_OT_render_still, SB_OT_render_realistic, SB_OT_render_anim,
               SB_PT_panel)

    def register():
        # 安全註冊：同一 Blender 工作階段重跑新版腳本時，舊類別可能
        # 還註冊著；先註銷同名舊類別再註冊，避免 "already registered"。
        for cls in CLASSES:
            try:
                bpy.utils.register_class(cls)
            except Exception:
                try:
                    bpy.utils.unregister_class(cls)
                except Exception:
                    pass
                bpy.utils.register_class(cls)
        if hasattr(bpy.types.Scene, "sunlight"):
            try:
                del bpy.types.Scene.sunlight
            except Exception:
                pass
        bpy.types.Scene.sunlight = bpy.props.PointerProperty(type=SB_Properties)

    def unregister():
        if hasattr(bpy.types.Scene, "sunlight"):
            del bpy.types.Scene.sunlight
        for cls in reversed(CLASSES):
            try:
                bpy.utils.unregister_class(cls)
            except Exception:
                pass


def _cli(argv):
    """命令列模式：blender --background --python sunlight_blender.py -- --package scene.json --render still|anim|preview --out 路徑"""
    args = {}
    i = 0
    while i < len(argv):
        if argv[i].startswith("--") and i + 1 < len(argv):
            args[argv[i][2:]] = argv[i + 1]
            i += 2
        else:
            i += 1
    if bpy is None:
        print("錯誤：需要在 Blender 內執行（找不到 bpy）")
        return 2
    if "package" not in args:
        print("用法：--package scene.json [--render still|anim|preview] [--out 路徑]")
        return 2
    info = import_package(args["package"])
    if args.get("light") in LIGHT_PRESETS:
        apply_light_preset(args["light"])
    print("匯入完成：", info)
    mode = args.get("render", "")
    out = args.get("out", "//render/sunlight_still.png")
    if mode == "preview":
        scene, _ = load_scene_package(args["package"])
        setup_render(scene, preview=True)
        render_still_safe(bpy.path.abspath(out), preview=True,
                          engine="EEVEE")
    elif mode == "still":
        render_still_safe(bpy.path.abspath(out))
    elif mode == "anim":
        render_animation(bpy.path.abspath(out))
    return 0


if __name__ == "__main__":
    if bpy is not None and "--" in sys.argv:
        sys.exit(_cli(sys.argv[sys.argv.index("--") + 1:]))
    elif bpy is not None:
        register()
        print("日光之湯 Sunlight-Builder V35 面板已註冊（3D 檢視按 N → 日光之湯）")

"""
A mensagem (CIEP) - aplica as texturas CC0 (Poly Haven) na CENA PRINCIPAL (Cycles).

Uso:  blender -b ciep.blend --python aplicar_texturas_cc0.py
      (ou abrir o .blend, aba Scripting > Open > Run Script, e salvar)

- Materiais PBR com projecao em caixa (coordenadas do objeto, em metros): nao precisa de UV.
- Cor + rugosidade + relevo (mapa de deslocamento como Bump).
- Cada material recebe as propriedades "cc0_pasta" e "cc0_tile"; os pipelines de VR e
  three.js leem isso para converter para UV e glTF.
- Pode rodar de novo quantas vezes quiser (reconstroi os materiais a partir da tabela).
- As texturas ficam em ../04_ThreeJS/texturas_cc0 e sao referenciadas por caminho relativo.
"""
import bpy, os
import numpy as np

try:
    AQUI = os.path.dirname(os.path.abspath(__file__))
except NameError:
    AQUI = ""
if not os.path.isdir(os.path.join(AQUI, "..", "04_ThreeJS", "texturas_cc0")):
    AQUI = os.path.join(os.path.expanduser("~"), "Desktop", "novovr", "01_Cena_Render_Cycles")
TEX = os.path.normpath(os.path.join(AQUI, "..", "04_ThreeJS", "texturas_cc0"))

def hx(h):
    return tuple(int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))

def lin(c):
    return tuple(x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in c)

def arquivos(pasta):
    d = os.path.join(TEX, pasta); fs = sorted(os.listdir(d))
    pick = lambda k: next((os.path.join(d, f) for f in fs if k in f.lower()), None)
    return pick("_diff") or pick("_col"), pick("_rough"), pick("_disp")

def grafite(path):
    """Versao grafite do metal verde (mantem arranhoes e ferrugem). Salva junto das texturas."""
    out = os.path.join(os.path.dirname(path), "metal_grafite_diff.png")
    if not os.path.exists(out):
        src = bpy.data.images.load(path)
        w, h = src.size; px = np.empty(w * h * 4, np.float32); src.pixels.foreach_get(px)
        px = px.reshape(-1, 4); rgb = px[:, :3]
        g = (rgb @ np.array([.3, .59, .11]))[:, None]
        rgb = np.clip(g + (rgb - g) * .18, 0, 1) / max(g.mean(), 1e-3) * .5
        px[:, :3] = np.clip(rgb, 0, 1)
        dst = bpy.data.images.new("_tmp_grafite", w, h, alpha=False)
        dst.pixels.foreach_set(px.ravel()); dst.filepath_raw = out; dst.file_format = "PNG"; dst.save()
        bpy.data.images.remove(src); bpy.data.images.remove(dst)
    return out

def neutro(path):
    """Tecido em tom neutro e claro (sem cor), para tingir com a cor de cada estofado."""
    out = os.path.join(os.path.dirname(path), "tecido_neutro_cor.png")
    if not os.path.exists(out):
        src = bpy.data.images.load(path)
        w, h = src.size; px = np.empty(w * h * 4, np.float32); src.pixels.foreach_get(px)
        px = px.reshape(-1, 4); g = (px[:, :3] @ np.array([.3, .59, .11]))[:, None]
        px[:, :3] = np.clip(g / max(g.mean(), 1e-3) * .78, 0, 1)
        dst = bpy.data.images.new("_tmp_neutro", w, h, alpha=False)
        dst.pixels.foreach_set(px.ravel()); dst.filepath_raw = out; dst.file_format = "PNG"; dst.save()
        bpy.data.images.remove(src); bpy.data.images.remove(dst)
    return out

def carregar(path, dados):
    img = bpy.data.images.load(path, check_existing=True)
    try:
        img.filepath = bpy.path.relpath(path)
    except ValueError:
        pass
    if dados:
        img.colorspace_settings.name = "Non-Color"
    return img

def media_linear(img):
    w, h = img.size; px = np.empty(w * h * 4, np.float32); img.pixels.foreach_get(px)
    m = px.reshape(-1, 4)[::7, :3].mean(0)
    return lin(tuple(m))

MANTEM_TOM = {"Piso_Direcao"}
def pbr_caixa(mat, pasta, tile, tint=None, recolor=None, relevo=.35, metal=0.0):
    diff, rough, disp = arquivos(pasta)
    if recolor:
        diff = recolor(diff)
    alvo = lin(hx(tint)) if tint else tuple(mat.diffuse_color[:3])
    nt = mat.node_tree
    out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
    b = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None) or nt.nodes.new("ShaderNodeBsdfPrincipled")
    for n in list(nt.nodes):
        if n not in (b, out):
            nt.nodes.remove(n)
    for inp in b.inputs:
        for l in list(inp.links):
            nt.links.remove(l)
    if not out.inputs["Surface"].is_linked:
        nt.links.new(b.outputs[0], out.inputs["Surface"])
    L = nt.links.new
    tc = nt.nodes.new("ShaderNodeNewGeometry")                  # coordenadas do mundo: a textura corre continua entre pecas vizinhas (sem emenda)
    mp = nt.nodes.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = (1 / tile,) * 3
    L(tc.outputs["Position"], mp.inputs["Vector"])
    # triplanar em coordenadas do mundo: tres projecoes (frente, lado, topo) misturadas pela direcao da face.
    # Continua entre pecas vizinhas e nao estica em pecas giradas (a projecao BOX do Blender usa o eixo de cada objeto).
    sep = nt.nodes.new("ShaderNodeSeparateXYZ"); L(mp.outputs["Vector"], sep.inputs["Vector"])
    nabs = nt.nodes.new("ShaderNodeVectorMath"); nabs.operation = "ABSOLUTE"; L(tc.outputs["Normal"], nabs.inputs[0])
    npw = nt.nodes.new("ShaderNodeVectorMath"); npw.operation = "MULTIPLY"; L(nabs.outputs["Vector"], npw.inputs[0]); L(nabs.outputs["Vector"], npw.inputs[1])
    npw2 = nt.nodes.new("ShaderNodeVectorMath"); npw2.operation = "MULTIPLY"; L(npw.outputs["Vector"], npw2.inputs[0]); L(npw.outputs["Vector"], npw2.inputs[1])
    pesos = nt.nodes.new("ShaderNodeSeparateXYZ"); L(npw2.outputs["Vector"], pesos.inputs["Vector"])
    soma = nt.nodes.new("ShaderNodeMath"); soma.operation = "ADD"; L(pesos.outputs["X"], soma.inputs[0]); L(pesos.outputs["Y"], soma.inputs[1])
    soma2 = nt.nodes.new("ShaderNodeMath"); soma2.operation = "ADD"; L(soma.outputs[0], soma2.inputs[0]); L(pesos.outputs["Z"], soma2.inputs[1])
    def plano(a1, a2):
        c = nt.nodes.new("ShaderNodeCombineXYZ"); L(sep.outputs[a1], c.inputs["X"]); L(sep.outputs[a2], c.inputs["Y"]); return c
    planos = (plano("Y", "Z"), plano("X", "Z"), plano("X", "Y"))         # projecao vista de X, de Y e de Z
    def tex(path, dados):
        img = carregar(path, dados); saidas = []
        for c, eixo in zip(planos, ("X", "Y", "Z")):
            t = nt.nodes.new("ShaderNodeTexImage"); t.image = img; L(c.outputs["Vector"], t.inputs["Vector"])
            w = nt.nodes.new("ShaderNodeMath"); w.operation = "DIVIDE"; L(pesos.outputs[eixo], w.inputs[0]); L(soma2.outputs[0], w.inputs[1])
            mul = nt.nodes.new("ShaderNodeVectorMath"); mul.operation = "SCALE"; L(t.outputs["Color"], mul.inputs[0]); L(w.outputs[0], mul.inputs["Scale"])
            saidas.append(mul)
        a1 = nt.nodes.new("ShaderNodeVectorMath"); a1.operation = "ADD"; L(saidas[0].outputs["Vector"], a1.inputs[0]); L(saidas[1].outputs["Vector"], a1.inputs[1])
        a2 = nt.nodes.new("ShaderNodeVectorMath"); a2.operation = "ADD"; L(a1.outputs["Vector"], a2.inputs[0]); L(saidas[2].outputs["Vector"], a2.inputs[1])
        class _Saida:                                                    # mesma interface do no de imagem (outputs["Color"])
            pass
        s_ = _Saida(); s_.outputs = {"Color": a2.outputs["Vector"]}; s_.image = img
        return s_
    td = tex(diff, False)
    fator = [min(1.8, a / max(m, 1e-3)) for a, m in zip(alvo, media_linear(td.image))]
    if mat.name in MANTEM_TOM:                                    # textura escura e cor clara: o teto por canal deixava cinza; aqui escala junto
        f = [a / max(m, 1e-3) for a, m in zip(alvo, media_linear(td.image))]; k = min(1.0, 3.0 / max(f)); fator = [v * k for v in f]
    mix = nt.nodes.new("ShaderNodeMix"); mix.data_type = "RGBA"; mix.blend_type = "MULTIPLY"
    next(i for i in mix.inputs if i.name == "Factor" and i.type == "VALUE").default_value = 1.0
    L(td.outputs["Color"], next(i for i in mix.inputs if i.name == "A" and i.type == "RGBA"))
    next(i for i in mix.inputs if i.name == "B" and i.type == "RGBA").default_value = (*fator, 1)
    L(next(o for o in mix.outputs if o.name == "Result" and o.type == "RGBA"), b.inputs["Base Color"])
    if rough:
        tr = tex(rough, True); sep = nt.nodes.new("ShaderNodeSeparateColor")
        L(tr.outputs["Color"], sep.inputs["Color"]); L(sep.outputs["Green"], b.inputs["Roughness"])
    if disp:
        tdp = tex(disp, True); bp = nt.nodes.new("ShaderNodeBump")
        bp.inputs["Strength"].default_value = relevo; bp.inputs["Distance"].default_value = .02
        L(tdp.outputs["Color"], bp.inputs["Height"]); L(bp.outputs["Normal"], b.inputs["Normal"])
    b.inputs["Metallic"].default_value = metal
    mat["cc0_metal"] = float(metal)
    mat["cc0_pasta"] = pasta
    mat["cc0_tile"] = float(tile)
    mat["cc0_tint"] = list(alvo)
    mat["cc0_recolor"] = recolor.__name__ if recolor else ""

# nome do material -> (pasta, tile em metros, cor alvo, recolor, forca do relevo)
import json as _json
try: _VIS = _json.load(open(os.path.join(AQUI or os.path.join(os.path.expanduser("~"), "Desktop", "novovr", "01_Cena_Render_Cycles"), "config_visual.json"), encoding="utf-8"))
except Exception: _VIS = {}
_FACH = ("fachada_gasta", 4.0, "#b3ab9e", neutro, .25) if _VIS.get("fachada") == "gasta" else ("fachada_concreto", 3.0, "#868580", neutro, .12) if _VIS.get("fachada") == "pintada" else ("fachada_concreto", 3.0, "#e9e8e3", neutro, .1)
TABELA = {
    "Asfalto":            ("asfalto", 3.0, "#3a3a3c", None, .5),
    "Meio_Fio_Concreto":  ("concreto", 1.5, None, None, .35),
    "Fachada_Branca":     _FACH,                                          # config_visual.json: concreto gasto (concrete_wall_006) ou branca (painted_plaster_wall)      # white_stucco (Poly Haven): concreto pintado de branco, como na foto
    "Laje_Pilotis":       ("fachada_concreto", 3.0, "#d8d6d0", neutro, .1),
    "Peitoril_Azul":      ("fachada_concreto", 2.0, "#3060c0", neutro, .1),
    "Peitoril_Branco":    ("fachada_concreto", 2.0, "#e6e4de", neutro, .1),
    "Piso_Patio":         ("piso_patio", 3.0, "#888986", neutro, .2),            # concrete_wall_008: placas lisas e claras do patio
    "Piso_Corredor":      ("piso_corredor", 2.0, "#3c3e41", None, .2),     # concrete_floor_worn_001: corredor grafite (foto 1 do autor)
    "Piso_Pilotis":       ("piso_corredor", 2.5, "#7c7d7a", neutro, .2),
    "Terra_Canteiro":     ("terra", 1.2, "#6b4a35", None, .4),            # brown_mud_leaves_01: terra vermelha com mato rasteiro
    "Concreto_Aparente":  ("concreto", 1.5, "#9c9c98", neutro, .3),            # arquibancada, bases: concreto aparente
    "Parede_Azul_1070":   ("fachada_concreto", 1.6, "#4b6c9c", neutro, .25),   # rampa: reboco pintado (o mesmo acabamento da barra azul dos corredores)
    "Corrimao_Galvanizado": ("metal_pintado", .5, "#a9adb1", neutro, .15),     # corrimao da rampa: tubo de aco galvanizado
    "Chapim_Concreto":    ("concreto", 1.5, "#a8a59e", neutro, .3),
    "Armario_Aco_Cinza":  ("metal_pintado", 1.0, "#8a8f94", neutro, .15),
    "Aco_Galvanizado":    ("metal_pintado", 1.0, "#9da2a6", neutro, .1),      # poste, mastro, alambrado: aco galvanizado com marcas de tempo
    "Grama":              ("grama", 1.5, "#56693a", None, .3),                 # leafy_grass
    "Piso_Granilite":     ("granilite", 2.4, "#b9b7b1", None, .1),
    "Piso_Direcao":       ("granilite", 1.6, "#d4bb92", None, .1),             # mesma placa, bege e maior: ceramica da sala da direcao             # granite_tile: placas de granilite
    "Azulejo_Branco":     ("azulejo", 1.0, "#e8e6df", None, .15),              # long_white_tiles
    # paredes internas: reboco pintado (painted_plaster_wall) com ondulacao e marcas de rolo, em vez do estuque liso
    "Reboco_Interno":     ("fachada_concreto", 1.6, "#e4e1d9", neutro, .3),
    "Barra_Azul":         ("fachada_concreto", 1.6, "#4a6fa3", neutro, .25),   # barra azul 1070 (PRO192-ALB-254.02), tom estimado
    "Muro_Reboco":        ("reboco", 2.0, "#dcd9d2", None, .3),
    "Laje_Teto":          ("fachada_branca", 2.5, "#eeece6", None, .05),
    "Porta_Madeira":      ("madeira_escura", 1.4, "#6b4a30", None, .15),
    "Porta_Madeira_Azul": ("metal_pintado", 1.0, "#2f63a8", neutro, .04),      # compensado liso pintado com esmalte (sem veio de madeira)
    "Madeira_Clara":      ("madeira_tabuas", 1.2, "#9a7650", None, .2),
    "Tronco_Arvore":      ("casca_arvore", 1.0, "#6b5a48", None, .4),
    "Poste_Metal":        ("metal_pintado", 1.0, "#3b3d40", grafite, .15),
    "Porta_Ferro":        ("metal_pintado", 1.0, "#5b6066", grafite, .15),
    "Grade_Metal":        ("metal_pintado", 1.0, "#2f3a46", grafite, .1),
    "Portao_Tubo_Azul":   ("metal_pintado", .5, "#2a5aa8", neutro, .2),       # portao de tela do corredor: tubo de ferro pintado de azul, gasto (pedido do autor, 04/12)
}
METAL = {"Portao_Tubo_Azul": .35,"Aco_Galvanizado": .6, "Armario_Aco_Cinza": .3, "Corrimao_Galvanizado": .7}
feitos = []
for nome, (pasta, tile, tint, rec, relevo) in TABELA.items():
    m = bpy.data.materials.get(nome)
    if m and os.path.isdir(os.path.join(TEX, pasta)):
        pbr_caixa(m, pasta, tile, tint, rec, relevo, METAL.get(nome, 0.0)); feitos.append(nome)
print("[CC0] %d materiais com texturas Poly Haven: %s" % (len(feitos), ", ".join(feitos)))
if bpy.app.background:
    bpy.ops.wm.save_mainfile()
    print("[CC0] cena principal salva")

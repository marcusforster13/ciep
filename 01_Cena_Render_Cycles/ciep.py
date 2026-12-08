"""
A mensagem - ocorrencia em uma escola: cena base para Blender 5.x (gera ciep.blend do zero)

Escola inspirada no CIEP Tancredo Neves (Rio de Janeiro). Referencias em ../_referencias/CIEP_Referencias_VR.
  - Do PROJETO-PADRAO dos CIEPs (acervo Fundacao Oscar Niemeyer, nao especifico desta unidade): bloco principal
    longo de 3 pavimentos em concreto aparente, malha de pilares em modulos, corredor central com salas dos dois
    lados (PRO192-ALB-107.03), terreo com arcadas, janelas em arco arredondado com peitoril pintado em cores
    alternadas (PRO192-ALB-254.02: "cores concretina"), passarela coberta com porticos em arco (foto "ft ciep 02").
  - Da UNIDADE TANCREDO NEVES (foto Leonardo Finotti / Arquitectura Viva): aparencia geral da fachada e do patio.
  - NENHUMA MEDIDA ABAIXO E OFICIAL. Todas sao ESTIMADAS a partir das proporcoes dos desenhos e fotos (ver
    MEDIDAS_ESTIMADAS no fim deste arquivo e 05_Treinamento/AMBIENTE_E_REFERENCIAS.md).

Area jogavel (primeira versao): entrada (portao e guarita), patio, passarela, galeria do terreo, recepcao, sala da
direcao, trecho do corredor central, banheiro masculino e uma sala de aula. O resto do predio e so volume externo.

Uso:  blender -b --factory-startup --python ciep.py
Unidades em metros. X = ao longo da fachada, Y = para dentro do predio (o patio fica em Y < 0), Z = para cima.
Sem logotipos e sem brasoes oficiais. Objetos I_* sao interativos; vazios P_* sao pontos usados pelo site.
"""
import bpy, bmesh, math, random, os
import numpy as np
from mathutils import Vector, Matrix

PI = math.pi
rnd = random.Random(2026)
try:
    AQUI = os.path.dirname(os.path.abspath(__file__))
except NameError:
    AQUI = os.path.join(os.path.expanduser("~"), "Desktop", "novovr", "01_Cena_Render_Cycles")

def say(m): print("[CIEP] " + m)

# ------------------------------------------------------------------ limpeza
for ob in list(bpy.data.objects):
    bpy.data.objects.remove(ob, do_unlink=True)
for c in list(bpy.data.collections):
    bpy.data.collections.remove(c)
scene = bpy.context.scene

def collection(name):
    c = bpy.data.collections.new(name); scene.collection.children.link(c); return c

# ------------------------------------------------------------------ materiais (mesmas funcoes do Cassino clandestino)
def hx(h): return tuple(int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))
def lin(c): return tuple(x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in c)

def mat(name, color, rough=.8, metal=0., emit=None, forca=0., alpha=None):
    m = bpy.data.materials.new(name)
    b = m.node_tree.nodes.get("Principled BSDF")
    c = lin(hx(color))
    b.inputs["Base Color"].default_value = (*c, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    if emit:
        b.inputs["Emission Color"].default_value = (*lin(hx(emit)), 1)
        b.inputs["Emission Strength"].default_value = forca
    if alpha is not None:
        b.inputs["Alpha"].default_value = alpha
        for attr, val in (("surface_render_method", "BLENDED"), ("blend_method", "BLEND")):
            try: setattr(m, attr, val)
            except Exception: pass
    m.diffuse_color = (*c, 1 if alpha is None else alpha)
    return m

def np_image(name, arr):
    h, w, _ = arr.shape
    rgba = np.ones((h, w, 4), dtype=np.float32); rgba[..., :3] = arr
    img = bpy.data.images.new(name, w, h, alpha=False)
    img.pixels.foreach_set(np.flipud(rgba).ravel()); img.pack()
    return img

def img_mat(name, img, tile_m, rough=.6):
    """Textura gerada, projetada em caixa (coordenadas do objeto, em metros)."""
    m = bpy.data.materials.new(name); nt = m.node_tree; b = nt.nodes.get("Principled BSDF")
    tex = nt.nodes.new("ShaderNodeTexImage"); tex.image = img
    tc = nt.nodes.new("ShaderNodeTexCoord"); mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1 / tile_m,) * 3
    tex.projection = "BOX"; tex.projection_blend = .1
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"]); nt.links.new(mp.outputs["Vector"], tex.inputs["Vector"])
    nt.links.new(tex.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = rough
    m.diffuse_color = (.5, .5, .5, 1)
    return m

def tela_mat(nome, img, forca=2.5):
    """Material com imagem e UV propria (prefixo Img_: o pipeline preserva a UV)."""
    m = bpy.data.materials.new("Img_" + nome); nt = m.node_tree; b = nt.nodes.get("Principled BSDF")
    t = nt.nodes.new("ShaderNodeTexImage"); t.image = img
    nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
    if forca:
        nt.links.new(t.outputs["Color"], b.inputs["Emission Color"]); b.inputs["Emission Strength"].default_value = forca
    b.inputs["Roughness"].default_value = .4
    return m

def tex_granilite(S=512):
    """Piso de granilite (comum em escolas publicas): fundo cinza com graos e juntas de dilatacao."""
    r = np.random.default_rng(4)
    a = np.ones((S, S, 3)) * np.array(hx("#9b9890")) * (1 + .03 * r.standard_normal((S, S, 1)))
    for cor, n in (("#5f5c58", 2600), ("#d8d4ca", 2200), ("#7a6a5a", 900)):
        ys, xs = r.integers(0, S, n), r.integers(0, S, n)
        for dy in (0, 1):
            for dx in (0, 1): a[(ys + dy) % S, (xs + dx) % S] = hx(cor)
    yy, xx = np.mgrid[0:S, 0:S]
    a[(xx % (S // 2) < 2) | (yy % (S // 2) < 2)] = hx("#4d4b47")
    return np.clip(a, 0, 1)

def tex_ceramica(cor, rejunte="#8d8a84", S=256, n=4):
    r = np.random.default_rng(int(sum(cor) * 1000)); cel = S // n
    a = np.kron(r.uniform(.9, 1.05, (n, n, 1)), np.ones((cel, cel, 1))) * np.array(cor)
    a *= (1 + .03 * r.standard_normal((S, S, 1)))
    yy, xx = np.mgrid[0:S, 0:S]
    a[(xx % cel < 2) | (yy % cel < 2)] = np.array(hx(rejunte))
    return np.clip(a, 0, 1)

def tex_persiana(S=256):
    """Janela de vidro com persiana horizontal por dentro (como nas fotos do acervo)."""
    yy, xx = np.mgrid[0:S, 0:S] / S
    lam = (yy * 18) % 1
    a = np.ones((S, S, 3)) * np.array(hx("#e2e3df")) * (.7 + .3 * np.sin(lam * PI) ** .6)[..., None]      # laminas claras (foto do Tancredo Neves)
    a[lam < .1] *= .45
    for xc in (.005, .33, .66, .995): a[(np.abs(xx - xc) < .01)] = hx("#9a9c9e")       # montantes de aluminio
    a[(np.abs(yy - .5) < .012)] = hx("#9a9c9e")                                         # travessa
    a *= (.85 + .15 * yy)[..., None]                                                    # um pouco de sombra no alto da abertura
    return np.clip(a, 0, 1)

def tex_persiana_ext(S=256, seed=7):
    """Janela vista da rua (foto do Tancredo Neves): sala escura ao fundo, persianas de laminas claras
    recolhidas em alturas diferentes em cada folha, caixilho de aluminio e travessa."""
    r = np.random.default_rng(seed); yy, xx = np.mgrid[0:S, 0:S] / S        # yy = 0 no alto da abertura
    a = np.ones((S, S, 3)) * np.array(hx("#1d1f21"))
    a *= (.75 + .5 * yy)[..., None]                                      # fundo da sala: um pouco mais claro perto do peitoril
    lam = (yy * 22) % 1
    for x0, x1 in ((.0, .33), (.33, .66), (.66, 1.0)):
        desce = r.uniform(.35, 1.0)                                      # ate onde a persiana desce nesta folha
        abert = r.uniform(.25, .6)                                       # laminas mais ou menos abertas
        m = (xx >= x0) & (xx < x1) & (yy < desce)
        cor = np.array(hx("#d9dad6")) * (.62 + .38 * np.sin(np.clip(lam / (1 - abert), 0, 1) * PI) ** .5)[..., None]
        fresta = lam > (1 - abert)
        a[m & ~fresta] = cor[m & ~fresta]
        a[m & fresta] *= 1.4
    for xc in (.006, .33, .66, .994): a[np.abs(xx - xc) < .012] = hx("#a3a5a7")
    a[np.abs(yy - .5) < .01] = hx("#a3a5a7")
    a *= (.8 + .2 * yy)[..., None]                                       # sombra da verga no alto
    return np.clip(a, 0, 1)

M = {
    "asfalto": mat("Asfalto", "#3a3a3c", .9), "faixa": mat("Pintura_Viaria_Branca", "#d8d6cc", .7),
    "meiofio": mat("Meio_Fio_Concreto", "#9c988f", .95),
    "concreto": mat("Concreto_Aparente", "#a6a29a", .95),
    "branco_fach": mat("Fachada_Branca", "#ecebe6", .85),      # foto do Tancredo Neves: concreto pintado de branco
    "pilotis": mat("Laje_Pilotis", "#dedcd6", .9), "piso_pilotis": mat("Piso_Pilotis", "#b9b6ae", .9),
    "peit_verm": mat("Peitoril_Azul", "#3060c0", .6), "peit_preto": mat("Peitoril_Branco", "#e6e4de", .6),   # azul e branco, como os CIEPs pintados hoje
    "junta": mat("Junta_Fachada", "#b9b8b2", .9), "barra_az": mat("Barra_Azul", "#4f74a8", .55), "palmeira": mat("Folha_Palmeira", "#4f7a3a", .8),
    "patio": mat("Piso_Patio", "#8f8b84", .9),
    "muro": mat("Muro_Reboco", "#d9d6cf", .95),
    "parede": mat("Reboco_Interno", "#e3dfd2", .92),
    "parede_az": mat("Parede_Azul_1070", "#5d7fae", .9),      # "as paredes serao pintadas de azul 1070" (PRO192-ALB-254.02); tom ESTIMADO
    "laje": mat("Laje_Teto", "#d2cec4", .95),
    "porta_mad": mat("Porta_Madeira", "#6b4a30", .6), "mad_cl": mat("Madeira_Clara", "#9a7650", .6),
    "porta_ferro": mat("Porta_Ferro", "#46607f", .5, .3), "poste": mat("Poste_Metal", "#3b3d40", .5, .3),
    "grade": mat("Grade_Metal", "#2f3a46", .5, .3),
    # peitoris pintados (sequencia de cores do desenho PRO192-ALB-254.02: 1006, 1038, 1070, 1035 - tons ESTIMADOS)
    "c1006": mat("Peitoril_Branco_1006", "#e9e7e0", .7), "c1038": mat("Peitoril_Amarelo_1038", "#e7a91c", .6),
    "c1070": mat("Peitoril_Azul_1070", "#3e6aa8", .6), "c1035": mat("Peitoril_Azul_Claro_1035", "#a9c2d8", .65),
    "vidro": mat("Vidro_Janela", "#3b4a52", .08, alpha=.55), "vidro_porta": mat("Vidro_Porta", "#9fb5bd", .05, alpha=.3),
    "escuro": mat("Interior_Escuro", "#1c1e20", .9),
    "esquadria": mat("Esquadria_Aluminio", "#3a3d42", .4, .3),
    "lamp_f": mat("Lampada_Fria", "#ffffff", .4, emit="#eaf2ff", forca=14),
    "preto": mat("Preto_Fosco", "#17181a", .6), "branco": mat("Plastico_Branco", "#eceae4", .45),
    "metal": mat("Metal_Escovado", "#8a8c8e", .35, .4), "inox": mat("Inox", "#b9bcc0", .3, .4),
    "verde_quadro": mat("Quadro_Verde", "#24473a", .7), "cortica": mat("Mural_Cortica", "#9a7650", .9),
    "quadro_branco": mat("Quadro_Branco", "#f3f3f0", .12), "porta_azul": mat("Porta_Azul", "#2f63a8", .45),
    "chapim": mat("Chapim_Concreto", "#a8a59e", .9), "galvanizado": mat("Aco_Galvanizado", "#9da2a6", .45, .25), "led": mat("Luminaria_LED", "#f4f7ff", .3, emit="#f4f7ff", forca=1.5), "muro_barra": mat("Muro_Barrado", "#8b8984", .9),
    "mancha": mat("Mancha_Escorrimento", "#3f3c36", .95, alpha=.35), "pvc": mat("Tubo_PVC", "#9b9d99", .45),
    "lix_azul": mat("Lixeira_Azul", "#1f5fb0", .45), "lix_verm": mat("Lixeira_Vermelha", "#c42020", .45),
    "lix_verde": mat("Lixeira_Verde", "#1f8a3a", .45), "lix_amar": mat("Lixeira_Amarela", "#e6b414", .45),
    "lix_cinza": mat("Lixeira_Cinza", "#6f726f", .5), "split": mat("Ar_Condicionado_Split", "#ecebe7", .35),
    "hidrante": mat("Caixa_Hidrante", "#b51f1f", .45), "saida": mat("Placa_Saida_Verde", "#0f8a3c", .4, emit="#18b050", forca=.6),
    "extintor_placa": mat("Placa_Extintor_Vermelha", "#c41e1e", .45), "faixa_am": mat("Demarcacao_Amarela", "#e2b21b", .6),
    "papel": mat("Papel", "#f6f3ea", .9), "papel_am": mat("Papel_Amarelo", "#efd77a", .9), "papel_az": mat("Papel_Azul", "#9cc2e6", .9),
    "tronco": mat("Tronco_Arvore", "#5c4b3c", 1), "folha": mat("Folhagem", "#3d6a35", .8), "terra": mat("Terra_Canteiro", "#5a4634", 1),
    "grama": mat("Grama", "#5f7d3a", .95),
    "texto_pr": mat("Texto_Preto", "#1a1a1a", .6), "texto_br": mat("Texto_Branco", "#f4f4f0", .6), "texto_az": mat("Texto_Azul", "#16307f", .6),
    "fita": mat("Fita_Isolamento", "#e8c21a", .5),
    "mochila": mat("Mochila_Tecido", "#2b3a55", .85), "mochila2": mat("Mochila_Detalhe", "#b3261e", .7),
    "pia": mat("Louca_Branca", "#eeede8", .25), "divisoria": mat("Divisoria_Granito", "#6b6862", .4),
    "cadeira_az": mat("Assento_Carteira_Verde", "#2f8a4f", .5), "tampo": mat("Tampo_Carteira", "#eeeeea", .4),      # foto da sala do Tancredo (2025): tampo branco, estrutura e cadeira verdes
    "estrutura_verde": mat("Estrutura_Carteira_Verde", "#2a7a47", .45, .2), "quadra": mat("Piso_Quadra", "#3f7a5a", .7), "telha": mat("Telha_Metalica", "#b9bcbd", .45, .3),
    "porta_amarela": mat("Porta_Amarela", "#e6b31e", .45),
    "pint_pm": mat("Viatura_Pintura_Branca", "#e9eaec", .3), "faixa_pm": mat("Viatura_Faixa_Azul", "#1e4fb8", .3),
    "giro_verm": mat("Giroflex_Vermelho", "#5a0a08", .2, emit="#ff1010", forca=.05),
    "giro_azul": mat("Giroflex_Azul", "#08205a", .2, emit="#1040ff", forca=.05),
    "brasao": mat("Brasao_(inserir_imagem_oficial)", "#c8cbd0", .5),
    "int_forro": mat("Interior_Forro", "#1d1f22", .9), "interior": mat("Interior_Carro", "#2a2b2e", .8),
    "tela": mat("Tela_Acesa", "#000000", .2, emit="#9fc4ff", forca=2.0),
}
M["piso"] = mat("Piso_Granilite", "#a9a7a2", .45)
M["piso_corredor"] = mat("Piso_Corredor", "#3c3e41", .45)   # corredores: piso grafite liso e gasto (foto do corredor de CIEP enviada pelo autor)          # textura CC0 granite_tile (aplicar_texturas_cc0.py)
M["azulejo"] = mat("Azulejo_Branco", "#e8e6df", .2)          # textura CC0 long_white_tiles
M["persiana"] = tela_mat("Janela_Persiana", np_image("janela_persiana", tex_persiana()), 0)
M["persiana_ext"] = tela_mat("Janela_Persiana_Externa", np_image("janela_persiana_ext", tex_persiana_ext()), 0)
M["persiana_ext"].use_backface_culling = True                   # so vista de fora (de dentro aparecem as laminas abertas)

# ------------------------------------------------------------------ geometria (mesmas funcoes do Cassino clandestino)
def finish(name, bm, loc, mats, col, parent=None, rot=(0, 0, 0), smooth=False, bevel=0.0, seg=2):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for p in me.polygons: p.use_smooth = smooth
    for m in (mats if isinstance(mats, (list, tuple)) else [mats]): me.materials.append(m)
    ob = bpy.data.objects.new(name, me); col.objects.link(ob)
    if parent: ob.parent = parent
    ob.location = loc; ob.rotation_euler = rot
    if bevel:
        b = ob.modifiers.new("Chanfro", "BEVEL"); b.width = bevel; b.segments = seg; b.limit_method = "ANGLE"
        for p in me.polygons: p.use_smooth = True
    return ob

def box(name, tam, pos, m, col, parent=None, rot=(0, 0, 0), bevel=0.0, seg=2):
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1); bmesh.ops.scale(bm, vec=Vector(tam), verts=bm.verts)
    return finish(name, bm, pos, m, col, parent, rot, bevel=bevel, seg=seg)

def cyl(name, r1, r2, h, pos, m, col, parent=None, rot=(0, 0, 0), seg=20):
    bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r1, radius2=r2, depth=h)
    return finish(name, bm, pos, m, col, parent, rot, smooth=True)

def barra(name, a, b, r, m, col, parent=None, seg=10):
    a, b = Vector(a), Vector(b); d = b - a
    ob = cyl(name, r, r, d.length, (a + b) / 2, m, col, parent, seg=seg)
    ob.rotation_euler = Vector((0, 0, 1)).rotation_difference(d.normalized()).to_euler()
    return ob

def esfera(nome, r, pos, m, col, parent=None, sub=2, esc=(1, 1, 1)):
    bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=r); bmesh.ops.scale(bm, vec=Vector(esc), verts=bm.verts)
    return finish(nome, bm, pos, m, col, parent, smooth=True)

def malha(name, verts, faces, m, col, parent=None, pos=(0, 0, 0), smooth=False, idx=None):
    me = bpy.data.meshes.new(name); me.from_pydata(verts, [], faces)
    bm = bmesh.new(); bm.from_mesh(me); bpy.data.meshes.remove(me)
    if idx:
        bm.faces.ensure_lookup_table()
        for f, i in zip(bm.faces, idx): f.material_index = i
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return finish(name, bm, pos, m, col, parent, smooth=smooth)

def texto_malha(conteudo, tam, espaco=1.0):
    cu = bpy.data.curves.new("_txt", "FONT"); cu.body = conteudo; cu.size = tam; cu.align_x = "CENTER"; cu.align_y = "CENTER"
    cu.resolution_u = 8 if tam >= .12 else 2; cu.space_character = espaco      # letreiros grandes com curva lisa (o O do REFEITORIO saia em octogono)
    tmp = bpy.data.objects.new("_txt_tmp", cu); scene.collection.objects.link(tmp)
    bpy.context.view_layer.update()
    me = bpy.data.meshes.new_from_object(tmp.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(tmp, do_unlink=True); bpy.data.curves.remove(cu)
    return me

VIRADO = {"-y": (PI / 2, 0, 0), "+y": (PI / 2, 0, PI), "-x": (PI / 2, 0, -PI / 2), "+x": (PI / 2, 0, PI / 2), "cima": (0, 0, 0)}
def texto(name, conteudo, tam, pos, virado, m, col, parent=None, espaco=1.0):
    me = texto_malha(conteudo, tam, espaco); me.name = name; me.materials.append(m)
    ob = bpy.data.objects.new(name, me); col.objects.link(ob)
    if parent: ob.parent = parent
    ob.location = pos; ob.rotation_euler = VIRADO[virado] if isinstance(virado, str) else virado
    return ob

def vazio(name, pos, col, rz=0.0, parent=None):
    e = bpy.data.objects.new(name, None); col.objects.link(e); e.location = pos; e.rotation_euler = (0, 0, rz)
    e.empty_display_size = .4
    if parent: e.parent = parent
    return e

def luz(name, tipo, watts, cor, pos, col, parent=None, alvo=None, **kw):
    l = bpy.data.lights.new(name, tipo); l.energy = watts; l.color = lin(hx(cor))
    for k, v in kw.items(): setattr(l, k, v)
    ob = bpy.data.objects.new(name, l); col.objects.link(ob); ob.location = pos
    if parent: ob.parent = parent
    if alvo is not None:
        ob.rotation_euler = (Vector(alvo) - Vector(pos)).to_track_quat("-Z", "Y").to_euler()
    return ob

def adesivo(name, ponto_f, nu, nv, col, parent=None, pos=(0, 0, 0), mat_=None):
    bm = bmesh.new(); uvl = bm.loops.layers.uv.new("UVMap")
    g = [[bm.verts.new(ponto_f(i / nu, j / nv)) for j in range(nv + 1)] for i in range(nu + 1)]
    for i in range(nu):
        for j in range(nv):
            f = bm.faces.new((g[i][j], g[i + 1][j], g[i + 1][j + 1], g[i][j + 1]))
            for lp, (a, b) in zip(f.loops, ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))):
                lp[uvl].uv = (a / nu, b / nv)
    return finish(name, bm, pos, mat_, col, parent, smooth=True)

DIR_U = {"-y": (1, 0, 0), "+y": (-1, 0, 0), "-x": (0, -1, 0), "+x": (0, 1, 0)}
def quadro(name, centro, virado, larg, alt, m, col, parent=None):
    du = Vector(DIR_U[virado]); c = Vector(centro)
    return adesivo(name, lambda u, v: c + du * (u - .5) * larg + Vector((0, 0, (v - .5) * alt)), 1, 1, col, parent, mat_=m)

def camera(nome, pos, alvo, lente=22):
    cd = bpy.data.cameras.new(nome); cd.lens = lente; cd.clip_end = 400
    ob = bpy.data.objects.new(nome, cd); C_LUZ.objects.link(ob); ob.location = pos
    ob.rotation_euler = (Vector(alvo) - Vector(pos)).to_track_quat("-Z", "Y").to_euler()
    return ob

import json as _json
try: VISUAL = _json.load(open(os.path.join(AQUI, "config_visual.json"), encoding="utf-8"))
except Exception: VISUAL = {}
FACHADA_GASTA = VISUAL.get("fachada", "branca") in ("gasta", "pintada")      # chave da fachada: config_visual.json
PH_DIR = os.path.join(AQUI, "modelos", "polyhaven"); _ph = {}
def modelo_ph(nome, asset, pos, rz=0.0, col=None, escala=1.0, max_tris=2000, alt=None, parent=None):
    """Modelo CC0 do Poly Haven (mesmo fluxo do Cassino e do Busca e Apreensao). Devolve None se o arquivo faltar."""
    if asset not in _ph:
        caminho = os.path.join(PH_DIR, asset, asset + "_1k.gltf")
        if not os.path.exists(caminho): _ph[asset] = None
        else:
            antes = set(bpy.data.objects); bpy.ops.import_scene.gltf(filepath=caminho); bpy.context.view_layer.update()
            novos = [o for o in bpy.data.objects if o not in antes]; malhas = [o for o in novos if o.type == "MESH"]
            for o in malhas:
                mw = o.matrix_world.copy(); o.parent = None; o.matrix_world = mw
            if len(malhas) > 1:
                with bpy.context.temp_override(active_object=malhas[0], selected_objects=malhas, selected_editable_objects=malhas):
                    bpy.ops.object.join()
            ob = malhas[0]; ob.data.transform(ob.matrix_world); ob.matrix_world = Matrix.Identity(4)
            for i, sl in enumerate(ob.material_slots):
                if sl.material: sl.material.name = "Modelo_PH_%s_%d" % (asset, i)
            tris = sum(len(pl.vertices) - 2 for pl in ob.data.polygons)
            if tris > max_tris:
                d = ob.modifiers.new("Reduzir", "DECIMATE"); d.ratio = max_tris / tris
                me = bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get())); ob.modifiers.clear()
            else: me = ob.data.copy()
            vs = [v.co for v in me.vertices]
            mn = Vector((min(v.x for v in vs), min(v.y for v in vs), min(v.z for v in vs))); mx = Vector((max(v.x for v in vs), max(v.y for v in vs), max(v.z for v in vs)))
            me.transform(Matrix.Translation((-(mn.x + mx.x) / 2, -(mn.y + mx.y) / 2, -mn.z)))
            for pl in me.polygons: pl.use_smooth = True
            me.name = "PH_" + asset
            for o in [o for o in bpy.data.objects if o not in antes]: bpy.data.objects.remove(o, do_unlink=True)
            _ph[asset] = (me, mx - mn)
    if not _ph[asset]: return None
    me, dims = _ph[asset]
    ob = bpy.data.objects.new(nome, me); (col or C_MOV).objects.link(ob)
    if parent: ob.parent = parent
    k = escala if alt is None else alt / dims.z
    ob.location = pos; ob.rotation_euler = (0, 0, rz); ob.scale = (k, k, k)
    for m in me.materials:                                                     # tamanho real (resolucao da textura no site)
        if m: m["tam_max"] = max(float(m.get("tam_max", 0)), max(dims) * k)
    return ob

def ponto(nome, x, y, olha=(0, -1), z=None):
    """Ponto usado pelo site (personagens, rotas): vazio P_<nome>; rz = para onde a pessoa olha."""
    return vazio("P_" + nome, (x, y, FZ if z is None else z), C_LUZ, math.atan2(olha[0], -olha[1]))

# ---- viatura (mesmo modelo e mesmas funcoes do Cassino clandestino: modelos/carros/perua.glb)
CARROS = os.path.join(AQUI, "modelos", "carros")
def repintar(img, cor, nome):
    w, h = img.size; px = np.empty(w * h * 4, np.float32); img.pixels.foreach_get(px); px = px.reshape(-1, 4)
    rgb = px[:, :3]; mx = rgb.max(1); mn = rgb.min(1); sat = (mx - mn) / np.maximum(mx, 1e-4)
    m = (sat > .3) & (mx > .12)
    if m.sum() < 100: return img
    ref = np.median(mx[m]); k = np.clip(mx[m] / ref, 0, 1.6)[:, None]
    rgb[m] = np.clip(np.array(hx(cor), np.float32)[None, :] * k, 0, 1)
    novo = bpy.data.images.new(nome, w, h, alpha=True); novo.pixels.foreach_set(px.ravel()); novo.pack()
    return novo

def carro_modelo(nome, col, arquivo, pos, rz, cor=None, escala=1.0):
    caminho = os.path.join(CARROS, arquivo + ".glb")
    if not os.path.exists(caminho): return None
    antes = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=caminho)
    novos = [o for o in bpy.data.objects if o not in antes]
    R = next(o for o in novos if o.parent is None); R.name = nome
    for o in novos:
        for c in list(o.users_collection): c.objects.unlink(o)
        col.objects.link(o)
        if o is not R: o.name = nome + "_" + o.name.split(".")[0]
    if escala != 1.0:
        for o in novos:
            if o.type == "MESH":
                o.data.transform(Matrix.Scale(escala, 4)); o.location = o.location * escala
    corpo = next(o for o in novos if o.type == "MESH" and "Carroceria" in o.name)
    feitos = {}
    for s in corpo.material_slots:
        m = s.material.copy(); m.name = "Modelo_%s_%s" % (nome, s.material.name.split(".")[0]); s.material = m
        b = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        tex = next((n for n in m.node_tree.nodes if n.type == "TEX_IMAGE" and n.outputs["Color"].is_linked and any(l.to_socket.name == "Base Color" for l in n.outputs["Color"].links)), None)
        nm = m.name.lower()
        if cor and tex and tex.image and not any(k in nm for k in ("glass", "optic", "decal")):
            tex.image = feitos.setdefault(tex.image.name, repintar(tex.image, cor, "pintura_%s_%s" % (nome, tex.image.name)))
        if "glass" in nm and b:
            for l in list(b.inputs["Alpha"].links): m.node_tree.links.remove(l)
            for l in list(b.inputs["Base Color"].links): m.node_tree.links.remove(l)
            b.inputs["Base Color"].default_value = (.03, .045, .055, 1); b.inputs["Alpha"].default_value = .8
            b.inputs["Roughness"].default_value = .06; b.inputs["Metallic"].default_value = 0
            for attr, val in (("surface_render_method", "BLENDED"), ("blend_method", "BLEND")):
                try: setattr(m, attr, val)
                except Exception: pass
    for o in novos:
        if o.type == "MESH" and o is not corpo:
            for s in o.material_slots:
                if s.material and not s.material.name.startswith("Modelo_"):
                    m = s.material.copy(); m.name = "Modelo_%s_%s" % (nome, s.material.name.split(".")[0]); s.material = m
    R.location = pos; R.rotation_euler = (0, 0, rz)
    bpy.context.view_layer.update()
    pts = [Vector(c) for c in corpo.bound_box]
    hw = max(abs(p.y) for p in pts); comp = max(p.x for p in pts) - min(p.x for p in pts); alt = max(p.z for p in pts)
    ev = corpo.evaluated_get(bpy.context.evaluated_depsgraph_get())
    def sup_y(x, z, lado):
        ok, lc, _, _ = ev.ray_cast(Vector((x, lado * 3.0, z)), Vector((0, -lado, 0)))
        return lc.y if ok else lado * hw
    return R, sup_y, {"hw": hw, "comp": comp, "alt": alt}

def faixa_lateral(nome, R, col, sup_y, x0, x1, z0, z1, m, n=24):
    for lado in (1, -1):
        vs, fs = [], []
        for i in range(n + 1):
            x = x0 + (x1 - x0) * i / n
            for z in (z0, z1): vs.append((x, sup_y(x, z, lado) + lado * .006, z))
        for i in range(n): fs.append((2 * i, 2 * i + 2, 2 * i + 3, 2 * i + 1))
        malha(nome, vs, fs, m, col, R)

def giroflex(R, col, x, z, larg=1.1):
    box("Giroflex_Base", (.32, larg, .05), (x, 0, z), M["preto"], col, R, bevel=.015)
    n = 6; w = larg / n
    for k in range(n):
        y = -larg / 2 + w * (k + .5)
        box("Giroflex_Lente_%d" % (k + 1), (.28, w * .92, .09), (x, y, z + .07), M["giro_verm"] if k < 3 else M["giro_azul"], col, R, bevel=.022)
    luz("Giroflex_Luz_Vermelha", "POINT", 0, "#ff1a10", (x, -.35, z + .2), col, R)
    luz("Giroflex_Luz_Azul", "POINT", 0, "#2050ff", (x, .35, z + .2), col, R)

# ================================================================== CIEP
# Proporcoes tiradas da foto do CIEP Tancredo Neves (Leonardo Finotti), assumindo modulo de 5 m (ESTIMADO):
#   janela 3,9 x 2,75 m, raio 0,95 m, peitoril colorido de ~0,9 m (vermelho ou preto, alternando de dois em dois);
#   piso a piso ~3,35 m; arcos do terreo 3,9 x 3,0 m; platibanda ~2 m acima da cobertura, lisa, com juntas;
#   terreo em pilotis abertos (ve-se atraves do predio) com a rampa no meio do vao; fachada de concreto pintado de branco.
# Planta (metros, ESTIMADA):
#   rua y -48 .. -40 · calcada y -40 .. -38 · muro em y = -38, portao x 0 .. 5 · patio y -38 .. 0
#   predio x -50 .. 50, y 0 .. 22 (20 modulos de 5 m). Terreo: pilotis abertos, exceto o bloco administrativo
#     bloco x -20 .. 20, y 3 .. 19 (galeria de 3 m na frente e nos fundos, sob os arcos)
#       frente  y 3 .. 10:  secretaria -20..-10 (fechada) · RECEPCAO -10..-2 · DIRECAO -2..6 · reunioes 6..20 (fechada)
#       corredor y 10 .. 13, de -20 a 20 (portas corta-fogo nas pontas)
#       fundos  y 13 .. 19: BANHEIRO MASC. -20..-12 · banheiro fem. -12..-6 · leitura -6..2 (fechadas) · SALA 104 2..12 · professores 12..20
#   rampa (marca dos CIEPs) nos pilotis, x 26 .. 34, visivel pelos arcos, como na foto
FZ = .15
PISO = 3.35
Z1, Z2, Z3 = FZ + PISO, FZ + 2 * PISO, FZ + 3 * PISO
X0, X1, PROF, MOD = -50.0, 50.0, 22.0, 5.0
PD = PISO - .35
GAL = 3.0
BX0, BX1, BY0, BY1 = -20.0, 20.0, GAL, PROF - GAL
YC0, YC1 = 10.0, 13.0
PX = 2.5                                                      # eixo do portao e da passarela (centro de um arco)

C_RUA = collection("01_Rua"); C_PAT = collection("02_Patio"); C_FAC = collection("03_Predio_Fachada")
C_TER = collection("04_Terreo_Interior"); C_PAS = collection("05_Passarela"); C_MOV = collection("06_Moveis")
C_GAL = collection("07_Pilotis"); C_INT = collection("08_Interativos"); C_LUZ = collection("09_Luzes_Cameras")
C_VEIC = collection("10_Viatura"); C_SOLTO = collection("12_Objetos_Soltos")
C_BLOQ = collection("98_Bloqueios")         # caixas so de colisao (troncos, lixeiras): nao aparecem no render nem no site
def bloqueio(nome, tam, pos):
    o = box(nome, tam, pos, M["preto"], C_BLOQ); o.hide_render = True; return o

def parede(nome, a, b, m, col, vaos=(), h=PD, t=.2, z0=FZ, ext=None, barra=None):
    """Parede reta entre a e b com vaos [(d0, d1, zbase, ztopo)] a partir de a. barra = (material, lados, altura):
    faixa pintada na parte de baixo (lados: -1 e/ou +1, o lado da parede para onde ela aparece)."""
    ax, ay = a; bx, by = b; horiz = abs(bx - ax) > abs(by - ay)
    L = abs(bx - ax) if horiz else abs(by - ay); sg = 1 if ((bx - ax) if horiz else (by - ay)) > 0 else -1
    def trecho(d0, d1, zb, zt, suf):
        if d1 - d0 < .01 or zt - zb < .01: return
        c = (d0 + d1) / 2
        pos = (ax + sg * c, ay, z0 + (zb + zt) / 2) if horiz else (ax, ay + sg * c, z0 + (zb + zt) / 2)
        box(nome + suf, (d1 - d0, t, zt - zb) if horiz else (t, d1 - d0, zt - zb), pos, m, col)
        if barra and zb < .01:
            mb, lados, hb = barra; hh = min(hb, zt)
            for ld in lados:
                off = ld * (t / 2 + .006)
                p2 = (pos[0], pos[1] + off, z0 + hh / 2) if horiz else (pos[0] + off, pos[1], z0 + hh / 2)
                box(nome + "_Barra", (d1 - d0, .012, hh) if horiz else (.012, d1 - d0, hh), p2, mb, col)
    if ext is None: ext = t / 2 if t >= .2 else -.07
    d = -ext
    for v0, v1, zb, zt in sorted(vaos):
        trecho(d, v0, 0, h, ""); trecho(v0, v1, 0, zb, "_Mureta"); trecho(v0, v1, zt, h, "_Verga"); d = v1
    trecho(d, L + ext, 0, h, "")

def contorno_arredondado(w, h, r, n=8):
    pts = []
    for cx, cy, a0 in ((w / 2 - r, h / 2 - r, 0), (-w / 2 + r, h / 2 - r, PI / 2), (-w / 2 + r, -h / 2 + r, PI), (w / 2 - r, -h / 2 + r, 1.5 * PI)):
        for k in range(n + 1):
            a = a0 + PI / 2 * k / n; pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts

def painel_simples(nome, w, h, fw, fh, r, fcz, esp, pos, m, col, fundo_aberto=False, rz=0.0):
    """Placa w x h (plano XZ, espessura esp) com abertura fw x fh de cantos arredondados (raio r), centro a fcz do centro
    da placa; fundo_aberto = arco (os pes descem retos ate a base). Feita por fatias horizontais."""
    furo = contorno_arredondado(fw, fh, r, 8)
    ys = sorted({round(y + fcz, 5) for _, y in furo})
    bot = -h / 2 if fundo_aberto else fcz - fh / 2
    bm = bmesh.new()
    def quad(x0, x1, y0, y1):
        if x1 - x0 < 1e-4 or y1 - y0 < 1e-4: return
        vs = [bm.verts.new(p) for p in ((x0, -esp / 2, y0), (x1, -esp / 2, y0), (x1, -esp / 2, y1), (x0, -esp / 2, y1),
                                          (x0, esp / 2, y0), (x1, esp / 2, y0), (x1, esp / 2, y1), (x0, esp / 2, y1))]
        for f in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (2, 3, 7, 6), (1, 2, 6, 5), (0, 4, 7, 3)):
            bm.faces.new([vs[i] for i in f])
    top = fcz + fh / 2
    quad(-w / 2, w / 2, top, h / 2)
    if not fundo_aberto: quad(-w / 2, w / 2, -h / 2, bot)
    def meia_larg(y):
        yy = y - fcz; hy = fh / 2 - r
        if abs(yy) <= hy or (fundo_aberto and yy < 0): return fw / 2
        d = abs(yy) - hy; return fw / 2 - r + math.sqrt(max(0, r * r - d * d))
    cortes = sorted({bot, top} | {y for y in ys if bot <= y <= top})
    for y0, y1 in zip(cortes, cortes[1:]):
        for s in (-1, 1):
            x_in0, x_in1 = s * meia_larg(y0), s * meia_larg(y1)
            vs = [bm.verts.new(p) for p in ((x_in0, -esp / 2, y0), (s * w / 2, -esp / 2, y0), (s * w / 2, -esp / 2, y1), (x_in1, -esp / 2, y1),
                                              (x_in0, esp / 2, y0), (s * w / 2, esp / 2, y0), (s * w / 2, esp / 2, y1), (x_in1, esp / 2, y1))]
            for f in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (2, 3, 7, 6), (0, 4, 7, 3)):
                try: bm.faces.new([vs[i] for i in f])
                except ValueError: pass
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return finish(nome, bm, pos, m, col, rot=(0, 0, rz))

# ------------------------------------------------------------------ 1. rua, calcada, muro e portao
box("Rua_Asfalto", (160, 8, .1), (0, -44, -.05), M["asfalto"], C_RUA)
for x in range(-76, 80, 6): box("Rua_Faixa", (3, .12, .01), (x, -44, .005), M["faixa"], C_RUA)
box("Calcada", (160, 2.2, .15), (0, -39.0, .075), M["meiofio"], C_RUA)
box("Meio_Fio", (160, .15, .2), (0, -40.05, .1), M["meiofio"], C_RUA)
MURO_H = 2.4
def muro(nome, a, b, h=MURO_H, gradil=0.0, sujeira=False):
    """Muro de escola publica: alvenaria rebocada e pintada, pilares a cada 3 m, chapim de concreto, barrado cinza
    embaixo (respingos de chuva) e manchas de escorrimento. gradil > 0: mureta de h metros com grade metalica por cima."""
    ax, ay = a; bx, by = b; horiz = abs(bx - ax) > abs(by - ay)
    L = abs(bx - ax) if horiz else abs(by - ay); sg = 1 if ((bx - ax) if horiz else (by - ay)) > 0 else -1
    P = lambda d, off=0.0: (ax + sg * d, ay + off, 0) if horiz else (ax + off, ay + sg * d, 0)
    def caixa(nm, d0, d1, esp, z0, z1, m, col, off=0.0):
        c = P((d0 + d1) / 2, off); box(nm, (d1 - d0, esp, z1 - z0) if horiz else (esp, d1 - d0, z1 - z0), (c[0], c[1], FZ + (z0 + z1) / 2), m, col)
    caixa(nome, 0, L, .15, 0, h, M["muro"], C_PAT)
    caixa(nome + "_Chapim", -.05, L + .05, .25, h, h + .06, M["chapim"], C_PAT)
    for ld in (-1, 1): caixa(nome + "_Barrado", 0, L, .012, 0, .45, M["muro_barra"], C_PAT, off=ld * .081)
    n = max(1, round(L / 3.0))
    for k in range(n + 1):
        d = min(L - .15, max(.15, L * k / n)); c = P(d)
        box(nome + "_Pilar_Muro", (.3, .3, h + (gradil + .1 if gradil else .05)), (c[0], c[1], FZ + (h + (gradil + .1 if gradil else .05)) / 2), M["muro"], C_PAT)
        if gradil: caixa(nome + "_Chapim_Pilar", d - .17, d + .17, .34, h + gradil + .1, h + gradil + .15, M["chapim"], C_PAT)
    if gradil:                                                    # grade: dois tubos horizontais e barras a cada 12 cm
        for z in (h + .12, h + gradil - .05): caixa(nome + "_Gradil_Tubo", 0, L, .04, z - .02, z + .02, M["grade"], C_SOLTO)
        for k in range(int(L / .12)):
            d = .06 + k * .12; caixa(nome + "_Gradil_Barra", d - .009, d + .009, .018, h + .06, h + gradil, M["grade"], C_SOLTO)
    if sujeira:                                                   # escorrimentos sob o chapim (decalques transparentes)
        for k in range(int(L / 2.2)):
            d = rnd.uniform(.3, L - .3); w = rnd.uniform(.25, .8); hh = rnd.uniform(.4, 1.3)
            for ld in (-1, 1): caixa(nome + "_Mancha", d - w / 2, d + w / 2, .004, h - hh, h - .02, M["mancha"], C_SOLTO, off=ld * .078)
# frente: mureta de 0,9 m com gradil de 1,6 m (deixa ver o patio da rua, comum nas escolas publicas); laterais e fundos: muro cheio
muro("Muro_Frente_O", (-56, -38), (PX - 3.25, -38), h=.9, gradil=1.6)
muro("Muro_Frente_L", (PX + 3.25, -38), (56, -38), h=.9, gradil=1.6)
muro("Muro_Lateral_O", (-56, -38), (-56, 24), sujeira=False); muro("Muro_Lateral_L", (56, -38), (56, 24), sujeira=False)
muro("Muro_Fundos", (-56, 24), (56, 24), sujeira=False)
for sx in (-1, 1):
    box("Portao_Coluna", (.5, .5, 2.9), (PX + sx * 3.25, -38, FZ + 1.45), M["muro"], C_PAT)
    box("Portao_Coluna_Chapim", (.62, .62, .06), (PX + sx * 3.25, -38, FZ + 2.93), M["chapim"], C_PAT)
r = vazio("Placa_Escola", (-12, -38.6, FZ), C_SOLTO)                    # placa da escola na frente da grade, sobre dois postes
for sx in (-1, 1): cyl("Placa_Escola_Poste", .04, .04, 2.6, (sx * 1.7, 0, 1.3), M["grade"], C_SOLTO, r, seg=10)
box("Placa_Escola_Chapa", (3.8, .05, 1.0), (0, 0, 2.2), M["branco"], C_SOLTO, r)
box("Placa_Escola_Faixa", (3.8, .055, .18), (0, 0, 1.79), M["texto_az"], C_SOLTO, r)
texto("Placa_Escola_Nome", "CIEP PRESIDENTE TANCREDO NEVES", .19, (0, -.03, 2.38), "-y", M["texto_az"], C_SOLTO, r)
texto("Placa_Escola_Sub", "ESCOLA PÚBLICA", .13, (0, -.03, 2.1), "-y", M["texto_pr"], C_SOLTO, r)
for sx in (-1, 1):
    r = vazio("Portao_Folha", (PX + sx * 2.95, -37.6, FZ), C_PAT, .08 if sx > 0 else PI - .08)   # aberta, encostada no muro por dentro
    box("Portao_Quadro_Sup", (2.9, .05, .06), (1.45, 0, 2.2), M["grade"], C_SOLTO, r)
    box("Portao_Quadro_Inf", (2.9, .05, .06), (1.45, 0, .1), M["grade"], C_SOLTO, r)
    for k in range(15): box("Portao_Barra", (.025, .025, 2.1), (.1 + k * .19, 0, 1.15), M["grade"], C_SOLTO, r)
GX, GY = 9.5, -35.6
parede("Guarita_Frente", (GX - 1.6, GY - 1.4), (GX + 1.6, GY - 1.4), M["muro"], C_PAT, vaos=[(.4, 2.8, 1.0, 2.1)], h=2.6)
parede("Guarita_Fundo", (GX - 1.6, GY + 1.4), (GX + 1.6, GY + 1.4), M["muro"], C_PAT, h=2.6)
parede("Guarita_Lado", (GX + 1.6, GY - 1.3), (GX + 1.6, GY + 1.3), M["muro"], C_PAT, h=2.6, ext=0.0)
parede("Guarita_Porta", (GX - 1.6, GY - 1.3), (GX - 1.6, GY + 1.3), M["muro"], C_PAT, vaos=[(1.5, 2.4, 0, 2.1)], h=2.6, ext=0.0)
box("Guarita_Laje", (3.6, 3.2, .15), (GX, GY, FZ + 2.67), M["branco_fach"], C_PAT)
box("Guarita_Vidro", (2.4, .02, 1.1), (GX, GY - 1.4, FZ + 1.55), M["vidro"], C_SOLTO)
box("Guarita_Bancada", (2.6, .5, .05), (GX, GY - 1.05, FZ + .9), M["mad_cl"], C_MOV)

# ------------------------------------------------------------------ 2. patio: placas de concreto em faixas, com juntas de grama (foto)
box("Patio_Grama", (112, 62, .1), (0, -7, FZ - .1), M["grama"], C_PAT)            # chao de grama sob tudo (aparece nas juntas)
FAIXA, JUNTA = 3.6, .13
x = -55.0
while x < 55:
    w = min(FAIXA, 55 - x)
    box("Patio_Placa", (w, 37.7, .1), (x + w / 2, -19.0, FZ - .05), M["patio"], C_PAT)
    x += w + JUNTA
for y in range(-34, 0, 6): box("Patio_Junta", (110, .025, .004), (0, y, FZ + .002), M["junta"], C_SOLTO)     # juntas transversais (serradas)
# mastros (sem bandeiras), arvores, palmeira e poste como na foto
for k, xm in enumerate((-9.0, -8.2, -7.4)):
    cyl("Mastro", .04, .05, 9.5 - k * .6, (xm, -12.5, FZ + (9.5 - k * .6) / 2), M["poste"], C_SOLTO, seg=10)
box("Mastro_Base", (2.6, 1.0, .3), (-8.2, -12.5, FZ + .15), M["branco_fach"], C_PAT)
def arvore(nome, x, y, alt=5.5, copa=2.2):
    cyl(nome + "_Tronco", .14, .2, alt * .55, (x, y, FZ + alt * .275), M["tronco"], C_PAT, seg=10)
    for k in range(5):
        a = k * 1.3; esfera(nome + "_Copa", copa * rnd.uniform(.7, 1.0), (x + math.cos(a) * copa * .5, y + math.sin(a) * copa * .5, FZ + alt * .62 + rnd.uniform(0, 1.2)), M["folha"], C_SOLTO, sub=2, esc=(1, 1, .75))
# copa realista de palmeira (jeriva): trazida do projeto "Casa em silencio" (DV), palmeiras.py
import zlib
# ------------------------------------------------------------------ textura: folha pinada vista de frente (atlas 2x1)
def textura_folha(W=1024, H=1024, semente=11):
    rnd = np.random.default_rng(semente)
    img = np.zeros((H, W, 4), np.float32)
    C = W // 2
    yy, xx = np.mgrid[0:H, 0:C].astype(np.float32)
    for cel in range(2):
        cor = np.zeros((H, C, 3), np.float32); alfa = np.zeros((H, C), np.float32)
        cx = C / 2
        # raque (nervura central), da base (v=0, embaixo da imagem) ate a ponta
        d = np.abs(xx - cx) < np.interp(yy, [0, H], [1.2, 3.2])
        cor[d] = (.42, .40, .18); alfa[d] = 1
        n = 54
        for k in range(n):
            t = (k + .5) / n                                    # 0 = ponta (topo da imagem), 1 = base
            y0 = 8 + t * (H - 20)
            for lado in (-1, 1):
                if rnd.random() < .06: continue                 # falhas naturais
                L = C * .47 * math.sin(math.pi * min(1, .12 + t * .95)) * rnd.uniform(.85, 1.08)
                ang = math.radians(rnd.uniform(50, 64))          # foliolo inclinado para a ponta
                ux, uy = lado * math.sin(ang), -math.cos(ang)
                ux2, uy2 = ux, uy + .35                          # pende levemente
                nn = math.hypot(ux2, uy2); ux2, uy2 = ux2 / nn, uy2 / nn
                dx, dy = xx - cx, yy - y0
                u = dx * ux2 + dy * uy2; v = -dx * uy2 + dy * ux2
                s = np.clip(u / max(L, 1), 0, 1)
                larg = 5.4 * np.sin(np.pi * np.clip(s * .95 + .03, 0, 1)) ** .6 + .6
                dentro = (u > 0) & (u < L) & (np.abs(v) < larg)
                base = np.array([.16, .33, .11]) * rnd.uniform(.85, 1.15) + np.array([.04, .05, .0]) * t
                tom = base * (.75 + .4 * (1 - s))[..., None] * (1 - .25 * (np.abs(v) / (larg + 1e-3)))[..., None]
                cor[dentro] = tom[dentro]; alfa[dentro] = 1
        cor *= (1 + .07 * rnd.standard_normal((H, C, 1))).astype(np.float32)
        img[:, cel * C:(cel + 1) * C, :3] = np.clip(cor, 0, 1); img[:, cel * C:(cel + 1) * C, 3] = alfa
    for _ in range(4):                                          # sangra a cor para a borda transparente (mipmap)
        vaz = img[..., 3] == 0
        viz = np.maximum.reduce([np.roll(img[..., :3], s, ax) for s in (1, -1) for ax in (0, 1)])
        img[..., :3] = np.where(vaz[..., None], viz, img[..., :3])
    return img

def _img_palm(nome, arr):
    img = bpy.data.images.get(nome)
    if img: bpy.data.images.remove(img)
    h, w, _ = arr.shape
    img = bpy.data.images.new(nome, w, h, alpha=True)
    img.pixels.foreach_set(np.flipud(arr).ravel()); img.pack()
    return img

def material_folha():
    m = bpy.data.materials.get("Folha_Palmeira") or bpy.data.materials.new("Folha_Palmeira")
    nt = m.node_tree; nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial"); b = nt.nodes.new("ShaderNodeBsdfPrincipled")
    t = nt.nodes.new("ShaderNodeTexImage"); t.image = _img_palm("textura_folha_palmeira", textura_folha())
    r = nt.nodes.new("ShaderNodeMath"); r.operation = "ROUND"
    nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
    nt.links.new(t.outputs["Alpha"], r.inputs[0]); nt.links.new(r.outputs[0], b.inputs["Alpha"])
    b.inputs["Roughness"].default_value = .5
    nt.links.new(b.outputs[0], out.inputs[0])
    for attr, val in (("surface_render_method", "DITHERED"), ("blend_method", "CLIP")):
        try: setattr(m, attr, val)
        except Exception: pass
    m.use_backface_culling = False
    return m

# ------------------------------------------------------------------ geometria da copa
def copa_palm(nome, topo, raio_tronco, rnd, m_folha, colecao, pai):
    bm = bmesh.new(); uvl = bm.loops.layers.uv.new("UVMap")
    n_folhas = 18
    for k in range(n_folhas):
        idade = k / (n_folhas - 1)                               # 0 = folha nova (em pe), 1 = velha (caida)
        az = k * 2.39996 + rnd.uniform(-.2, .2)                  # angulo de ouro: distribui em volta
        theta = math.radians(18 + idade * 62 + rnd.uniform(-6, 6))   # inclinacao a partir da vertical
        L = rnd.uniform(2.3, 3.0) * (.85 + .15 * (1 - abs(idade - .55)))
        g = .55 + idade * 1.5                                    # quanto o peso puxa para baixo
        d = Vector((math.cos(az) * math.sin(theta), math.sin(az) * math.sin(theta), math.cos(theta)))
        p = topo + Vector((math.cos(az), math.sin(az), 0)) * raio_tronco * .6
        N = 11; passo = L / N
        pts, tans = [p.copy()], []
        for i in range(N):
            d = (d - Vector((0, 0, g * passo * .55))).normalized()
            p = p + d * passo; pts.append(p.copy()); tans.append(d.copy())
        tans.append(tans[-1])
        celula = rnd.randrange(2); u0 = celula * .5
        for faixa, giro in ((0, 0.0), (1, math.radians(rnd.choice((-1, 1)) * rnd.uniform(55, 70)))):
            largura_max = rnd.uniform(.95, 1.15) * (1 if faixa == 0 else .8)
            dobra = math.radians(rnd.uniform(22, 34))            # asas caidas (V)
            linhas = []
            for i, (pt, tg) in enumerate(zip(pts, tans)):
                tv = i / N
                w = largura_max * math.sin(math.pi * min(1, .1 + tv * .98)) ** .7 * .5 + .04
                lado = tg.cross(Vector((0, 0, 1)))
                if lado.length < 1e-4: lado = Vector((1, 0, 0))
                lado.normalize()
                lado = Matrix.Rotation(giro, 3, tg) @ lado
                baixo = tg.cross(lado).normalized()
                if baixo.z > 0: baixo = -baixo
                asaE = (-lado * math.cos(dobra) + baixo * math.sin(dobra)) * w
                asaD = (lado * math.cos(dobra) + baixo * math.sin(dobra)) * w
                linhas.append([bm.verts.new(pt + asaE), bm.verts.new(pt), bm.verts.new(pt + asaD)])
            for i in range(N):
                for j in range(2):
                    f = bm.faces.new((linhas[i][j], linhas[i][j + 1], linhas[i + 1][j + 1], linhas[i + 1][j]))
                    for lp, (uu, vv) in zip(f.loops, ((j * .5, i / N), ((j + 1) * .5, i / N), ((j + 1) * .5, (i + 1) / N), (j * .5, (i + 1) / N))):
                        lp[uvl].uv = (u0 + .004 + uu * .492, .004 + vv * .992)   # v=0 na base da folha (embaixo da textura)
    # base da copa: bainhas das folhas (um bulbo curto em volta do topo do tronco)
    me = bpy.data.meshes.new(nome)
    bm.to_mesh(me); bm.free()
    for poly in me.polygons: poly.use_smooth = True
    me.materials.append(m_folha)
    ob = bpy.data.objects.new(nome, me); colecao.objects.link(ob)
    if pai:
        ob.parent = pai; ob.matrix_parent_inverse = pai.matrix_world.inverted()
    ob["detalhado"] = True; ob["palmeira_v2"] = True
    return ob, len(me.polygons) * 2

def tex_tronco_palm(W=256, H=512, seed=5):
    """Casca do jeriva: cinza, lisa, com aneis horizontais irregulares (cicatrizes das folhas) a cada ~7 cm."""
    r = np.random.default_rng(seed); yy, xx = np.mgrid[0:H, 0:W]; yy = yy / H; xx = xx / W
    a = np.ones((H, W, 3)) * np.array(hx("#8b8478"))
    a *= (.9 + .1 * r.random((H, 1, 1)))                                  # faixas horizontais de tom
    ond = .006 * np.sin(xx * 2 * PI * 3 + r.uniform(0, 6))                 # aneis levemente ondulados
    for k in range(17):
        y0 = (k + r.uniform(-.15, .15)) / 17
        d = np.abs(((yy + ond - y0 + .5) % 1) - .5)
        a *= (1 - .45 * np.exp(-(d / .0045) ** 2))[..., None]              # linha escura do anel
        a *= (1 + .08 * np.exp(-((d - .012) / .008) ** 2))[..., None]      # borda clara logo abaixo
    a *= (.92 + .16 * r.random((H, W)))[..., None] ** .5                   # granulado
    a[..., 0] *= 1.02; a[..., 2] *= .95
    return np.clip(a, 0, 1)
def palmeira(nome, x, y, alt=9.0):
    """Palmeira: tronco levemente curvo + copa de 18 folhas arqueadas com textura de foliolos (como no projeto DV)."""
    # tronco: um tubo unico e curvo (sem emendas), com textura de aneis das folhas que cairam
    if "tronco_palm" not in M:
        M["tronco_palm"] = tela_mat("Tronco_Jeriva", np_image("tronco_jeriva_aneis", tex_tronco_palm()), 0)
    bm = bmesh.new(); uvl = bm.loops.layers.uv.new("UVMap"); N, SEG = 28, 12; aneis = []   # mesmo nome das outras malhas (senao o lightmap do patio usa a UV errada)
    for i in range(N + 1):
        t = i / N; c = Vector((x + .25 * math.sin(t * 2), y, FZ + alt * t))
        r = (.19 - .06 * t) * (1 + .05 * math.sin(t * 9) + (.12 if t < .04 else 0))   # leve barriga e base mais larga
        aneis.append([bm.verts.new(c + Vector((math.cos(2 * PI * j / SEG) * r, math.sin(2 * PI * j / SEG) * r, 0))) for j in range(SEG)])
    for i in range(N):
        for j in range(SEG):
            j2 = (j + 1) % SEG
            f = bm.faces.new((aneis[i][j], aneis[i][j2], aneis[i + 1][j2], aneis[i + 1][j]))
            for lp, (uu, vv) in zip(f.loops, ((j, i), (j + 1, i), (j + 1, i + 1), (j, i + 1))):
                lp[uvl].uv = (uu / SEG, vv / N * alt / 1.2)                  # textura repete a cada 1,2 m de altura
    finish(nome + "_Tronco", bm, (0, 0, 0), M["tronco_palm"], C_PAT, smooth=True)
    topo = Vector((x + .25 * math.sin(2), y, FZ + alt - .05))
    copa_palm(nome + "_Copa", topo, .12, random.Random(zlib.crc32(nome.encode())), material_folha(), C_SOLTO, None)
def arvore_proc(name, loc, flor=False):
    """Arvore procedural trazida do projeto 'Casa em silencio' (DV): galhos ramificados afinando + folhas individuais."""
    from mathutils import Euler
    rr = random.Random(sum(map(ord, name)) * 7919); larga = "Amendoeira" in name
    g = vazio(name, loc, C_PAT, rr.random() * 2 * PI); wood, leaf = bmesh.new(), bmesh.new()
    def galho(p, d, L, r, depth):
        end = p + d * L
        m = Matrix.Translation((p + end) / 2) @ d.to_track_quat("Z", "Y").to_matrix().to_4x4()
        bmesh.ops.create_cone(wood, cap_ends=False, segments=10 if depth > 2 else 6, radius1=r, radius2=r * .7, depth=L, matrix=m)
        if depth == 0:
            for k in range(30):
                c = end + Vector((rr.gauss(0, .5), rr.gauss(0, .5), rr.gauss(.1, .3))); sz = rr.uniform(.1, .17)
                q = Euler((rr.random() * PI, rr.random() * PI, rr.random() * PI)).to_matrix()
                leaf.faces.new([leaf.verts.new(c + q @ (Vector(v) * sz)) for v in ((-1, -.45, 0), (0, -.6, .05), (1, 0, 0), (0, .6, .05), (-1, .45, 0))])
            return
        for i in range(3 if depth > 1 else rr.choice((2, 3))):
            ax = Vector((rr.uniform(-1, 1), rr.uniform(-1, 1), 0)); ax = ax if ax.length >= .1 else Vector((1, 0, 0))
            nd = Matrix.Rotation(rr.uniform(.7, 1.1) if larga else rr.uniform(.35, .75), 3, ax.normalized()) @ d
            nd.z = max(nd.z, .05 if larga else .2); nd.normalize()
            galho(end, nd, L * rr.uniform(.62, .8), r * .62, depth - 1)
    galho(Vector((0, 0, 0)), Vector((rr.uniform(-.08, .08), rr.uniform(-.08, .08), 1)).normalized(), 2.6 if larga else 2.3, .17, 4)
    finish(name + "_Galhos", wood, (0, 0, 0), M["tronco"], C_PAT, g, smooth=True)
    finish(name + "_Folhas", leaf, (0, 0, 0), M["folha"], C_SOLTO, g)
    return g
def canteiro(nome, x, y, lado=2.4):
    """Canteiro de arvore no patio: mureta baixa de concreto e terra vermelha com mato rasteiro (textura CC0)."""
    # mureta de 15 cm em volta e a terra uns 8 cm mais funda que a borda (antes a terra ficava rente ao topo)
    e = .15; H_ = .15
    for dx, dy, sx, sy in ((0, -(lado - e) / 2, lado, e), (0, (lado - e) / 2, lado, e), (-(lado - e) / 2, 0, e, lado - 2 * e), ((lado - e) / 2, 0, e, lado - 2 * e)):
        box(nome + "_Canteiro", (sx, sy, H_), (x + dx, y + dy, FZ + H_ / 2), M["chapim"], C_PAT)
    box(nome + "_Canteiro_Terra", (lado - 2 * e, lado - 2 * e, .07), (x, y, FZ + .035), M["terra"], C_PAT)
canteiro("Palmeira", 21.15, -2.8, 1.8)
palmeira("Palmeira", 21.0, -2.8)
bloqueio("Bloqueio_Tronco_Palmeira", (.3, .3, 2.0), (21.1, -2.8, FZ + 1.0))
# arvores: poucas, mas realistas - jacaranda (especie brasileira) do Poly Haven, reduzido para VR por modelos/preparar_arvores.py
_arv = {}
def arvore_real(nome, arquivo, x, y, rz=0.0):
    if arquivo not in _arv:
        cam = os.path.join(AQUI, "modelos", "arvores", arquivo); _arv[arquivo] = None
        if os.path.exists(cam):
            antes = set(bpy.data.objects); bpy.ops.import_scene.gltf(filepath=cam)
            novos = [o for o in bpy.data.objects if o not in antes]; ob = next(o for o in novos if o.type == "MESH")
            me = ob.data.copy(); me.transform(ob.matrix_world)
            for i, m in enumerate(me.materials):
                if m: m.name = "Modelo_Arvore_" + m.name.split(".")[0]      # o pipeline mantem a UV e a imagem do modelo
            for o in novos: bpy.data.objects.remove(o, do_unlink=True)
            _arv[arquivo] = me
    if not _arv[arquivo]: return arvore(nome, x, y)
    ob = bpy.data.objects.new(nome, _arv[arquivo]); C_SOLTO.objects.link(ob); ob.location = (x, y, FZ); ob.rotation_euler = (0, 0, rz)
    bloqueio("Bloqueio_Tronco_" + nome, (.45, .45, 2.2), (x, y, FZ + 1.1))       # so o tronco bloqueia a passagem
    canteiro(nome, x, y)
arvore_real("Jacaranda_1", "jacaranda.glb", -24.0, -24.0, .4)
arvore_real("Jacaranda_2", "jacaranda.glb", 24.0, -31.0, 2.1)
# (arbustos removidos a pedido do autor: so ocupavam triangulos)
for k, (x, y, rz) in enumerate(((-14, -7, 0), (-20, -7, 0), (14, -7, 0), (28, -7, 0), (-12, -22, PI / 2), (14, -22, PI / 2))):
    r = vazio("Banco_Patio", (x, y, FZ), C_PAT, rz)
    box("Banco_Patio_Tampo", (2.2, .45, .1), (0, 0, .45), M["branco_fach"], C_PAT, r)
    for sx in (-1, 1): box("Banco_Patio_Pe", (.2, .4, .4), (sx * .85, 0, .2), M["branco_fach"], C_PAT, r)

def poste_led(nome, x, y, rz, alt=8.0):
    """Poste de iluminacao comum no Brasil: coluna conica de aco galvanizado, base de concreto, braco curvo e luminaria LED."""
    r = vazio(nome, (x, y, FZ), C_SOLTO, rz)
    box(nome + "_Base", (.5, .5, .3), (0, 0, .15), M["chapim"], C_PAT, r)
    cyl(nome + "_Coluna", .1, .055, alt, (0, 0, .3 + alt / 2), M["galvanizado"], C_SOLTO, r, seg=12)
    pts = [(0, 0, alt + .25), (.15, 0, alt + .55), (.6, 0, alt + .78), (1.4, 0, alt + .88)]
    for a, b in zip(pts, pts[1:]): barra(nome + "_Braco", a, b, .035, M["galvanizado"], C_SOLTO, r, seg=8)
    box(nome + "_Luminaria", (.62, .3, .08), (1.65, 0, alt + .86), M["galvanizado"], C_SOLTO, r, rot=(0, -.08, 0), bevel=.02)
    box(nome + "_LED", (.5, .24, .01), (1.65, 0, alt + .815), M["led"], C_SOLTO, r, rot=(0, -.08, 0))
    box(nome + "_Caixa_Eletrica", (.18, .1, .3), (0, -.1, 1.6), M["galvanizado"], C_SOLTO, r)
for k, (x, y, rz) in enumerate(((-26, -3.5, PI / 2 + .3), (16, -18, PI), (-14, -18, 0), (PX + 4.5, -36.5, PI / 2))):
    poste_led("Poste_Patio_%d" % k, x, y, rz)

# ------------------------------------------------------------------ 3. predio: estrutura, fachadas e cobertura
NM = int((X1 - X0) / MOD)
JW, JH, JR = 3.9, 2.75, .95                                   # janela (foto)
AW, AH, AR = 3.9, 3.0, 1.35                                   # arco do terreo (foto)
# a laje do 1o pavimento (com o vao da rampa) fica na secao 4b
box("Laje_Cobertura", (X1 - X0, PROF, .4), ((X0 + X1) / 2, PROF / 2, Z3 - .2), M["branco_fach"], C_FAC)
# volumes fechados dos pavimentos superiores: secao 4b (o trecho x 10 .. 40 do 1o pavimento e acessivel)
PL_H = 2.0
# frente toda no mesmo plano (como nas fotos): platibanda, fachada dos andares e arcos do terreo com a face a 17 cm do eixo
for y in (-.02, PROF + .02):
    box("Platibanda", (X1 - X0 + .3, .3, PL_H - .2), ((X0 + X1) / 2, y, Z3 + (PL_H - .2) / 2), M["branco_fach"], C_FAC)      # comeca onde a fachada termina (sem sobrepor: nada de flicker)
for x in (X0 - .1, X1 + .1):
    box("Platibanda_Lateral", (.3, PROF + .3, PL_H - .2), (x, PROF / 2, Z3 + (PL_H - .2) / 2), M["branco_fach"], C_FAC)
    box("Empena", (.3, PROF + .2, Z3 - Z1), (x, PROF / 2, (Z1 + Z3) / 2), M["branco_fach"], C_FAC)
# juntas da fachada (linhas finas da foto): horizontal na altura da cobertura e verticais na platibanda, a cada modulo
# (juntas decorativas retiradas a pedido do autor: no site pareciam listras)
# fachadas dos pavimentos superiores: uma janela arredondada por modulo; peitoril vermelho ou preto, de dois em dois
for fy, rz, lado in ((0.0, 0.0, -1), (PROF, PI, 1)):
    for a, z0 in enumerate((Z1, Z2)):
        for k in range(NM):
            xc = X0 + MOD * (k + .5); zc = z0 + PISO / 2
            painel_simples("Fachada_Painel", MOD, PISO, JW, JH, JR, -.05, .34, (xc, fy, zc), M["branco_fach"], C_FAC, rz=rz)
            verm = ((k // 2) + a) % 2 == (0 if a == 1 else 1)
            zb = zc - .05 - JH / 2
            box("Fachada_Peitoril_Cor", (JW - .04, .14, .92), (xc, fy - lado * .03, zb + .46), M["peit_verm" if verm else "peit_preto"], C_FAC)
            quadro("Fachada_Janela", (xc, fy - lado * .1, zb + .92 + (JH - .92) / 2), "-y" if lado < 0 else "+y", JW - .1, JH - .92, M["persiana"], C_SOLTO)
            # vista da rua: a mesma janela com a sala escura ao fundo, 2 cm para fora (de dentro continua a persiana clara)
            quadro("Fachada_Janela_Externa", (xc, fy - lado * .08, zb + .92 + (JH - .92) / 2), "-y" if lado < 0 else "+y", JW - .1, JH - .92, M["persiana_ext"], C_SOLTO)
# terreo: arcos na frente e nos fundos (pilotis)
for fy0, rz in ((0.0, 0.0), (PROF, PI)):
    fy = fy0 + (.105 if fy0 == 0.0 else -.105)                  # arcos recuados 10,5 cm: a face fica no plano da fachada (sem degrau)
    for k in range(NM):
        xc = X0 + MOD * (k + .5)
        # parede dos arcos ate a laje do 1o andar numa peca so (antes: parede + viga separada, que deixava uma linha horizontal)
        HA = Z1 - FZ
        painel_simples("Arcada_Arco", MOD, HA, AW, AH, AR, -(HA - AH) / 2, .55, (xc, fy, FZ + HA / 2), M["branco_fach"], C_FAC, fundo_aberto=True, rz=rz)
        # face de baixo do trecho reto no topo do arco (o painel em fatias deixava ali um vao preto, vendo o oco da parede)
        box("Arcada_Arco_Teto", (AW - 2 * AR + .06, .545, .02), (xc, fy, FZ + AH + .008), M["branco_fach"], C_FAC)
    for k in range(NM + 1):
        box("Arcada_Coluna", (MOD - AW - .04, .53, PD), (X0 + MOD * k, fy, FZ + PD / 2), M["branco_fach"], C_FAC)      # por dentro da parede dos arcos: a face fica lisa, sem ressalto nem linha (a parede ja tem o trecho entre os arcos)
# nome da escola na faixa lisa do topo da fachada, em letras-caixa de metal escovado (como nas fotos dos CIEPs repintados)
M["letra_metal"] = mat("Letra_Metal_Escovado", "#8a6a3c", .35, .7)       # bronze: le bem contra a fachada cinza
def letreiro_metal(nome, conteudo, tam, pos, prof=.03):
    cu = bpy.data.curves.new("_let", "FONT"); cu.body = conteudo; cu.size = tam; cu.align_x = "CENTER"; cu.align_y = "CENTER"
    cu.resolution_u = 8 if tam >= .12 else 2; cu.extrude = prof / 2; cu.bevel_depth = .002; cu.space_character = 1.05
    tmp = bpy.data.objects.new("_let_tmp", cu); scene.collection.objects.link(tmp); bpy.context.view_layer.update()
    me = bpy.data.meshes.new_from_object(tmp.evaluated_get(bpy.context.evaluated_depsgraph_get())); me.name = nome
    bpy.data.objects.remove(tmp, do_unlink=True); bpy.data.curves.remove(cu); me.materials.append(M["letra_metal"])
    ob = bpy.data.objects.new(nome, me); C_SOLTO.objects.link(ob); ob.location = pos; ob.rotation_euler = VIRADO["-y"]
    return ob
letreiro_metal("Fachada_Letreiro", "CIEP TANCREDO NEVES", .95, (0.0, -.19, Z3 + PL_H / 2 - .2), prof=.04)
# pilotis: piso, pilares internos (linha do meio) e a rampa
box("Piso_Pilotis", (X1 - X0, PROF, .15), ((X0 + X1) / 2, PROF / 2, FZ - .075), M["piso_pilotis"], C_GAL)
for k in range(NM + 1):
    x = X0 + MOD * k
    if BX0 - .5 <= x <= BX1 + .5: continue
    box("Pilotis_Coluna", (.6, .6, PD), (x, PROF / 2, FZ + PD / 2), M["branco_fach"], C_GAL)

# ------------------------------------------------------------------ 4. bloco administrativo (terreo)
box("Piso_Terreo_Jogavel", (BX1 - BX0, BY1 - BY0, .15), (0, (BY0 + BY1) / 2, FZ - .073), M["piso"], C_TER)
box("Piso_Corredor_Terreo", (BX1 - BX0, YC1 - YC0, .004), (0, (YC0 + YC1) / 2, FZ + .004), M["piso_corredor"], C_TER)
M["piso_direcao"] = mat("Piso_Direcao", "#d6cbb5", .3)          # sala da direcao: ceramica bege clara (pedido do autor); textura em aplicar_texturas_cc0.py
box("Piso_Direcao", (8.0, YC0 - BY0, .004), (2.0, (BY0 + YC0) / 2, FZ + .004), M["piso_direcao"], C_TER)
box("Terreo_Forro", (BX1 - BX0, BY1 - BY0, .02), (0, (BY0 + BY1) / 2, FZ + PD - .02), M["laje"], C_TER)
def janelas_frente(xa, xb, entrada=None, divisorias=()):
    vaos = []
    for k in range(NM):
        xc = X0 + MOD * (k + .5)
        if not (xa < xc < xb): continue
        if any(abs(xc - d) < 1.6 for d in divisorias): continue          # a janela cruzaria a parede entre duas salas
        if entrada and entrada[0] < xc < entrada[1]: vaos.append((xc - xa - 1.0, xc - xa + 1.0, 0, 2.3))
        else: vaos.append((xc - xa - 1.5, xc - xa + 1.5, 1.0, 2.4))
    return vaos
for y, nome, entrada, divs in ((BY0, "Bloco_Parede_Frente", (-10, -5), (-10.0, -2.0, 6.0)), (BY1, "Bloco_Parede_Fundos", None, (-12.0, -6.0, 2.0, 12.0))):
    vaos = janelas_frente(BX0, BX1, entrada, divs)
    parede(nome, (BX0, y), (BX1, y), M["parede"], C_TER, vaos=vaos, t=.25)
    for v0, v1, zb, zt in vaos:
        xc = BX0 + (v0 + v1) / 2
        if zb < .5:
            box(nome + "_Porta_Vidro_Caixilho", (v1 - v0, .06, .06), (xc, y, FZ + 2.3), M["esquadria"], C_SOLTO); continue
        box(nome + "_Janela_Vidro", (v1 - v0, .03, zt - zb), (xc, y, FZ + (zb + zt) / 2), M["vidro"], C_SOLTO)
        box(nome + "_Janela_Montante", (.05, .05, zt - zb), (xc, y, FZ + (zb + zt) / 2), M["esquadria"], C_SOLTO)
        aberta = (y == BY0 and -10 < xc < 6) or (y == BY1 and (-20 < xc < -12 or 2 < xc < 12))
        if not aberta: box(nome + "_Janela_Fundo", (v1 - v0, .05, zt - zb), (xc, y + (.6 if y == BY0 else -.6), FZ + (zb + zt) / 2), M["escuro"], C_SOLTO)
def tex_tela_losango(W=256, H=512, n=14):
    """Tela de arame em losango (alambrado), fundo transparente."""
    yy, xx = np.mgrid[0:H, 0:W]; u = xx / W * n; v = yy / H * n * 2
    d1 = np.abs(((u + v) % 1) - .5); d2 = np.abs(((u - v) % 1) - .5)
    al = ((d1 > .41) | (d2 > .41)).astype(np.float32)
    rgba = np.zeros((H, W, 4), np.float32); rgba[..., 0], rgba[..., 1], rgba[..., 2] = .14, .32, .62; rgba[..., 3] = al
    return rgba
M["tela_portao"] = bpy.data.materials.new("Img_Tela_Portao_alpha")
_nt = M["tela_portao"].node_tree; _b = _nt.nodes.get("Principled BSDF"); _t = _nt.nodes.new("ShaderNodeTexImage")
_im = bpy.data.images.new("tela_portao_alpha", 256, 512, alpha=True); _im.pixels.foreach_set(np.flipud(tex_tela_losango()).ravel()); _im.pack(); _t.image = _im
_nt.links.new(_t.outputs["Color"], _b.inputs["Base Color"]); _nt.links.new(_t.outputs["Alpha"], _b.inputs["Alpha"]); _b.inputs["Metallic"].default_value = .4
for attr, val in (("surface_render_method", "BLENDED"), ("blend_method", "BLEND")):
    try: setattr(M["tela_portao"], attr, val)
    except Exception: pass
M["tubo_portao"] = mat("Portao_Tubo_Azul", "#2a5aa8", .45, .4)
def portao_tela(nome, dobradica, rz, larg, h0=2.05, h1=2.45):
    """Folha de portao: quadro em tubo azul, tela losango e topo em arco (sobe da dobradica ate a ponta livre)."""
    r = vazio(nome, (dobradica[0], dobradica[1], FZ), C_SOLTO, rz)
    topo = lambda u: h0 + (h1 - h0) * math.sin(u * PI / 2)
    adesivo(nome + "_Tela", lambda u, v: Vector((u * larg, 0, .05 + v * (topo(u) - .05))), 8, 1, C_SOLTO, r, mat_=M["tela_portao"])
    for xs in (0, larg): barra(nome + "_Montante", (xs, 0, 0), (xs, 0, topo(xs / larg)), .022, M["tubo_portao"], C_SOLTO, r, seg=8)
    for z in (.05, 1.05): barra(nome + "_Travessa", (0, 0, z), (larg, 0, z), .018, M["tubo_portao"], C_SOLTO, r, seg=8)
    for k in range(6):
        u0, u1 = k / 6, (k + 1) / 6
        barra(nome + "_Arco", (u0 * larg, 0, topo(u0)), (u1 * larg, 0, topo(u1)), .02, M["tubo_portao"], C_SOLTO, r, seg=8)
    for zd in (.35, 1.75): box(nome + "_Dobradica", (.05, .05, .1), (0, 0, zd), M["metal"], C_SOLTO, r)
    return r
for x in (BX0, BX1):                                            # laterais do bloco: porta corta-fogo no corredor
    parede("Bloco_Lateral", (x, BY0), (x, BY1), M["parede"], C_TER, vaos=[(YC0 - BY0 + .4, YC1 - BY0 - .4, 0, 2.5)], t=.25)
    sx = 1 if x > 0 else -1                                       # portao de tela em duas folhas, aberto para fora (foto de corredor de CIEP)
    for yh, fech in ((YC0 + .4, PI / 2), (YC1 - .4, -PI / 2)):
        aberto = fech - sx * (1 if fech > 0 else -1) * math.radians(92)       # aberto a 90 graus, como na foto
        portao_tela("Corredor_Portao", (x + sx * .13, yh), aberto, (YC1 - YC0 - .8) / 2)
    # abertura em arco: preenche a parede acima da curva das folhas (sobe de 2,05 m nos lados a 2,45 m no meio)
    ya, yb, ym = YC0 + .4, YC1 - .4, (YC0 + YC1) / 2
    for y_borda in (ya, yb):
        vs, fs, n_ = [], [], 10
        for i in range(n_ + 1):
            u = i / n_; yy = y_borda + (ym - y_borda) * u; zc = FZ + 2.05 + .4 * math.sin(u * PI / 2)
            for xx in (x - .125, x + .125): vs += [(xx, yy, zc), (xx, yy, FZ + 2.5)]
        for i in range(n_):
            a, b = 4 * i, 4 * (i + 1)
            fs += [(a, a + 1, b + 1, b), (a + 2, b + 2, b + 3, a + 3), (a, b, b + 2, a + 2)]
        malha("Corredor_Arco_Portao", vs, fs, M["parede"], C_TER)
    if x > 0: continue                                     # deste lado ja tem a placa verde de SAIDA (ficavam duas)
    texto("Corredor_Porta_Placa", "SAÍDA" if x > 0 else "SAÍDA · PILOTIS", .09, (x - (.2 if x > 0 else -.2), (YC0 + YC1) / 2, FZ + 2.7), "-x" if x > 0 else "+x", M["texto_pr"], C_SOLTO)
    box("Corredor_Porta_Placa_Fundo", (.012, 1.0 if x > 0 else 1.6, .22), (x - (.19 if x > 0 else -.19), (YC0 + YC1) / 2, FZ + 2.7), M["branco"], C_SOLTO)   # placa com fundo: de fora nao aparece espelhada
BARRA = (M["barra_az"], (1,), 1.4)
# corredor: parede da frente (y = 10) e dos fundos (y = 13), barra azul 1070 do lado do corredor
parede("Corredor_Parede_Frente", (BX0, YC0), (BX1, YC0), M["parede"], C_TER, barra=(M["barra_az"], (1,), 1.4),
       vaos=[(-15.4 - BX0, -14.5 - BX0, 0, 2.1), (-8.2 - BX0, -5.4 - BX0, 0, 2.4), (12.5 - BX0, 13.4 - BX0, 0, 2.1)])
parede("Corredor_Parede_Fundos", (BX0, YC1), (BX1, YC1), M["parede"], C_TER, barra=(M["barra_az"], (-1,), 1.4),
       vaos=[(-16.5 - BX0, -15.6 - BX0, 0, 2.1), (-9.5 - BX0, -8.6 - BX0, 0, 2.1), (-2.5 - BX0, -1.6 - BX0, 0, 2.1), (6.5 - BX0, 7.4 - BX0, 0, 2.1), (16.0 - BX0, 16.9 - BX0, 0, 2.1)])
for x in (-10.0, -2.0, 6.0):
    vaos = [(2.0, 2.9, 0, 2.1)] if x == -2.0 else []           # direcao <-> recepcao (y 5.0 .. 5.9)
    parede("Divisoria_Frente", (x, BY0), (x, YC0), M["parede"], C_TER, vaos=vaos, ext=0.0)
for x in (-12.0, -6.0, 2.0, 12.0):
    parede("Divisoria_Fundos", (x, YC1), (x, BY1), M["parede"], C_TER, ext=0.0)
# barra azul tambem na recepcao (parede da galeria, por dentro)
box("Recepcao_Barra", (1.4, .012, 1.4), (-9.3, BY0 + .137, FZ + .7), M["barra_az"], C_TER)      # dos dois lados da porta de entrada (x -8.5 .. -6.5)
box("Recepcao_Barra", (4.4, .012, 1.4), (-4.3, BY0 + .137, FZ + .7), M["barra_az"], C_TER)
# placas das salas (cada uma com nome proprio, para trocar pelo modelo do autor: modelos/placa_<slug>_realista.glb)
import unicodedata
def _slug(t): return unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower().replace(" · ", " ").replace(" ", "_").replace("__", "_")
PLACAS_PORTA = {}                                          # nome do objeto -> (slug, lado para onde o texto olha)
for x, y, nome, vir, z in ((-14.95, YC0 + .11, "SECRETARIA", "+y", 2.3), (12.95, YC0 + .11, "SALA DE REUNIÕES", "+y", 2.3), (-6.8, YC0 + .11, "RECEPÇÃO", "+y", 2.62),
                           (-16.05, YC1 - .11, "BANHEIRO MASCULINO", "-y", 2.3), (-9.05, YC1 - .11, "BANHEIRO FEMININO", "-y", 2.3), (-2.05, YC1 - .11, "SALA DE LEITURA", "-y", 2.3),
                           (6.95, YC1 - .11, "SALA 104", "-y", 2.3), (16.45, YC1 - .11, "SALA DOS PROFESSORES", "-y", 2.3), (-7.5, BY0 - .14, "ENTRADA · RECEPÇÃO", "-y", 2.62)):
    sl = _slug(nome); PLACAS_PORTA["Placa_Sala_" + sl] = (sl, vir)
    box("Placa_Sala_" + sl, (len(nome) * .075 + .2, .02, .2), (x, y, FZ + z), M["branco"], C_SOLTO)
    texto("Placa_Sala_" + sl + "_Texto", nome, .09, (x, y + (.012 if vir == "+y" else -.012), FZ + z), vir, M["texto_pr"], C_SOLTO)
PLACAS_PORTA["Placa_Sala_direcao"] = ("direcao", "-x")          # placa branca igual as outras, na parede que olha para -x
box("Placa_Sala_direcao", (.02, len("DIREÇÃO") * .075 + .2, .2), (-2.14, 5.45, FZ + 2.35), M["branco"], C_SOLTO)
texto("Placa_Sala_direcao_Texto", "DIREÇÃO", .09, (-2.152, 5.45, FZ + 2.35), "-x", M["texto_pr"], C_SOLTO)
# portas fechadas do corredor: madeira pintada de azul (veio leve sob a tinta), folha lisa, batente e
# macaneta de alavanca com espelho (antes era so uma placa azul lisa)
M.update({"porta_mad_az": mat("Porta_Madeira_Azul", "#2f63a8", .3), "batente_corr": mat("Batente_Porta_Corredor", "#e6e2d6", .55),
          "ferragem": mat("Ferragem_Porta", "#9ea2a6", .3, .8)})
def porta_corredor(x, y, s):
    box("Porta_Fechada", (.9, .05, 2.08), (x, y, FZ + 1.04), M["porta_mad_az"], C_TER)
    f = y + s * .027                                             # face da porta voltada para o corredor
    for dx in (-.48, .48): box("Porta_Fechada_Batente", (.06, .27, 2.13), (x + dx, y, FZ + 1.065), M["batente_corr"], C_TER)
    box("Porta_Fechada_Batente", (1.02, .27, .06), (x, y, FZ + 2.13), M["batente_corr"], C_TER)
    # folha lisa, como as portas de escola publica (sem frisos de almofada, a pedido do autor)
    box("Porta_Fechada_Espelho", (.05, .01, .2), (x + .34, f + s * .004, FZ + 1.0), M["ferragem"], C_SOLTO, bevel=.004)
    cyl("Porta_Fechada_Roseta", .022, .022, .02, (x + .34, f + s * .012, FZ + 1.05), M["ferragem"], C_SOLTO, rot=(PI / 2, 0, 0), seg=12)
    box("Porta_Fechada_Macaneta", (.12, .018, .016), (x + .29, f + s * .03, FZ + 1.05), M["ferragem"], C_SOLTO, bevel=.006)
    box("Porta_Fechada_Chave", (.008, .006, .022), (x + .34, f + s * .01, FZ + .94), M["preto"], C_SOLTO)
for x, y, s_ in ((-14.95, YC0, 1), (12.95, YC0, 1), (-9.05, YC1, -1), (-2.05, YC1, -1), (16.45, YC1, -1)):
    porta_corredor(x, y, s_)

# ---- recepcao (x -10 .. -2, y 3 .. 10)
r = vazio("Recepcao_Balcao", (-8.6, 6.4, FZ), C_MOV, PI / 2)      # 40 cm mais longe da parede (pedido do autor, 01/12)
box("Recepcao_Balcao_Frente", (2.8, .5, 1.05), (0, 0, .525), M["mad_cl"], C_MOV, r)
box("Recepcao_Balcao_Tampo", (3.0, .65, .04), (0, .05, 1.07), M["mad_cl"], C_MOV, r)
modelo_ph("Recepcao_Cadeira_Atendente", "plastic_monobloc_chair_01", (-9.25, 6.4, FZ), -PI / 2, C_SOLTO, max_tris=3000)
box("Recepcao_Mural", (2.4, .03, 1.2), (-3.4, BY0 + .15, FZ + 1.95), M["cortica"], C_TER)
for k in range(7):
    box("Recepcao_Mural_Aviso", (rnd.uniform(.25, .4), .01, rnd.uniform(.3, .4)), (-4.4 + k * .3 + rnd.uniform(-.05, .05), BY0 + .17, FZ + 1.75 + (k % 2) * .4), M[("papel", "papel_am", "papel_az")[k % 3]], C_SOLTO)
texto("Recepcao_Mural_Titulo", "AVISOS", .12, (-3.4, BY0 + .175, FZ + 2.65), "+y", M["texto_az"], C_SOLTO)
for k in range(4):
    modelo_ph("Recepcao_Cadeira", "plastic_monobloc_chair_01", (-4.6 + k * .6, BY0 + .5, FZ), PI, C_SOLTO, max_tris=3000)
# relogio de parede do autor (o mesmo do projeto Violencia Domestica: modelos/relogio_parede.glb). O modelo tem o fundo em
# y = 0 e a frente para -y; rz gira a frente (0 = -y, PI/2 = +x, PI = +y). Sem o arquivo, cai no relogio simples.
_REL = {}
def relogio(nome, x, y, z, rz):
    arq = os.path.join(AQUI, "modelos", "relogio_parede.glb")
    if "pecas" not in _REL:
        _REL["pecas"] = []
        if os.path.exists(arq):
            antes = set(bpy.data.objects); bpy.ops.import_scene.gltf(filepath=arq)
            for o in [o for o in bpy.data.objects if o not in antes]:
                if o.type == "MESH":
                    for m in o.data.materials:
                        if m and not m.name.startswith("Modelo_"): m.name = "Modelo_Relogio_" + m.name.split(".")[0]   # o pipeline mantem UV e imagem
                    _REL["pecas"].append((o.data, o.matrix_world.copy()))
                bpy.data.objects.remove(o, do_unlink=True)
    r = vazio(nome, (x, y, z), C_SOLTO, rz)
    if not _REL["pecas"]:
        cyl(nome + "_Aro", .16, .16, .04, (0, -.02, 0), M["preto"], C_SOLTO, r, rot=(PI / 2, 0, 0), seg=24)
        cyl(nome + "_Mostrador", .14, .14, .045, (0, -.022, 0), M["branco"], C_SOLTO, r, rot=(PI / 2, 0, 0), seg=24)
        return
    for k, (me, mw) in enumerate(_REL["pecas"]):
        ob = bpy.data.objects.new("%s_Peca_%d" % (nome, k), me); C_SOLTO.objects.link(ob); ob.parent = r; ob.matrix_parent_inverse.identity(); ob.matrix_basis = mw
relogio("Relogio_Parede", -9.9, 6.4, FZ + 2.45, PI / 2)       # na parede atras do balcao da recepcao (antes ficava atras do ar-condicionado)
# ---- direcao (x -2 .. 6, y 3 .. 10)
r = vazio("Direcao_Mesa", (2.4, 7.0, FZ), C_MOV)
box("Direcao_Mesa_Tampo", (1.7, .85, .04), (0, 0, .75), M["mad_cl"], C_MOV, r)
box("Direcao_Mesa_Gaveteiro", (.45, .75, .7), (.6, 0, .37), M["mad_cl"], C_MOV, r)
box("Direcao_Mesa_Painel", (1.6, .03, .55), (0, .38, .45), M["mad_cl"], C_MOV, r)
modelo_ph("Direcao_Cadeira_Diretora", "plastic_monobloc_chair_01", (2.4, 7.85, FZ), 0, C_SOLTO, max_tris=3000)       # de frente para a mesa
for x in (1.8, 3.0): modelo_ph("Direcao_Cadeira_Visita", "plastic_monobloc_chair_01", (x, 6.1, FZ), PI, C_SOLTO, max_tris=3000)
# armario de aco cinza de 2 portas (o de escola publica / almoxarifado), no lugar do armario de madeira pintada
M.update({"aco_cinza": mat("Armario_Aco_Cinza", "#8a8f94", .45, .3), "aco_cinza_esc": mat("Armario_Aco_Frisos", "#5e6267", .5, .3)})
def armario_aco(nome, x, y, rz, larg=.9, prof=.45, alt=1.98):
    r = vazio(nome, (x, y, FZ), C_MOV, rz)                      # frente para -y (local)
    box(nome + "_Corpo", (larg, prof, alt - .06), (0, 0, .06 + (alt - .06) / 2), M["aco_cinza"], C_MOV, r, bevel=.008)
    for sx in (-1, 1):
        box(nome + "_Pe", (.04, prof - .04, .06), (sx * (larg / 2 - .04), 0, .03), M["aco_cinza_esc"], C_MOV, r)
        # portas: leve recuo, frisos e venezianas de ventilacao em cima e embaixo
        xc = sx * larg / 4
        box(nome + "_Porta", (larg / 2 - .02, .012, alt - .16), (xc, -prof / 2 - .004, .06 + (alt - .06) / 2), M["aco_cinza"], C_MOV, r, bevel=.004)
        for zv in (.32, alt - .3):
            for k in range(5):
                box(nome + "_Veneziana", (larg / 2 - .16, .006, .012), (xc, -prof / 2 - .011, zv + k * .03), M["aco_cinza_esc"], C_SOLTO, r)
    box(nome + "_Friso_Central", (.008, .006, alt - .16), (0, -prof / 2 - .011, .06 + (alt - .06) / 2), M["aco_cinza_esc"], C_SOLTO, r)
    box(nome + "_Puxador", (.025, .03, .14), (.05, -prof / 2 - .025, 1.05), M["aco_cinza_esc"], C_SOLTO, r, bevel=.006)
    cyl(nome + "_Fechadura", .012, .012, .012, (-.05, -prof / 2 - .016, 1.05), M["metal"], C_SOLTO, r, rot=(PI / 2, 0, 0), seg=10)
    # caixas de arquivo em cima (comum nos armarios das escolas)
    box(nome + "_Caixa_Arquivo", (.36, .26, .26), (-.18, .02, alt + .13), M["papel_az"], C_SOLTO, r, rot=(0, 0, .08))
    box(nome + "_Caixa_Arquivo", (.36, .26, .22), (.22, 0, alt + .11), M["papel_am"], C_SOLTO, r, rot=(0, 0, -.05))
armario_aco("Direcao_Armario", 5.55, 4.2, -PI / 2)
modelo_ph("Direcao_Estante", "wooden_bookshelf_worn", (5.6, 8.6, FZ), -PI / 2, C_MOV, alt=1.8)
box("Direcao_Quadro_Avisos", (1.6, .03, 1.0), (2.4, YC0 - .14, FZ + 1.6), M["cortica"], C_TER)
for k in range(5): box("Direcao_Quadro_Papel", (.3, .01, .38), (1.8 + k * .3, YC0 - .16, FZ + 1.55 + (k % 2) * .1), M[("papel", "papel_am")[k % 2]], C_SOLTO)
modelo_ph("Direcao_Ventilador", "ceiling_fan", (2.0, 6.0, FZ + PD - .5), 0, C_SOLTO, alt=.5)
# ------------------------------------------------------------------ pecas no padrao das escolas publicas brasileiras
# Modeladas aqui (desenho proprio), com o visual das pecas comuns no Brasil: carteira padrao FNDE (tubo de aco e
# polipropileno), louca sanitaria nacional, divisorias de granito cinza, bebedouro industrial de inox, valvula de
# descarga de parede. Cada peca e montada uma vez e a malha e reaproveitada em todas as copias.
M.update({
    "granito": mat("Granito_Cinza_Andorinha", "#77736d", .35), "louca": mat("Louca_Sanitaria", "#f1f0eb", .15),
    "borda_abs": mat("Borda_ABS_Cinza", "#6c6f73", .5), "laminado_azul": mat("Laminado_Azul", "#3f6fb0", .4),
    "metal_cromo": mat("Metal_Cromado", "#c7cacd", .2, .45), "pp_preto": mat("Polipropileno_Preto", "#1f2022", .6),
    "mdf_madeira": mat("MDF_Madeirado", "#a77f55", .5),
})
C_TMP = collection("_tmp_pecas")
_pecas = {}
def peca(chave, montar):
    """Monta a peca uma vez (objetos temporarios -> uma malha so) e devolve a malha."""
    if chave in _pecas: return _pecas[chave]
    antes = set(C_TMP.objects); montar(); novos = [o for o in C_TMP.objects if o not in antes]
    bpy.context.view_layer.update()
    for o in novos:                                             # aplica modificadores (chanfros) e transformacoes
        me = bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get())); me.transform(o.matrix_world)
        o.modifiers.clear(); o.data = me; o.parent = None; o.matrix_world = Matrix.Identity(4)
    with bpy.context.temp_override(active_object=novos[0], selected_objects=novos, selected_editable_objects=novos):
        bpy.ops.object.join()
    me = novos[0].data; me.name = "Peca_" + chave
    for p in me.polygons: p.use_smooth = False
    bpy.data.objects.remove(novos[0], do_unlink=True); _pecas[chave] = me
    return me
def por(nome, chave, montar, x, y, z, rz, col):
    ob = bpy.data.objects.new(nome, peca(chave, montar)); col.objects.link(ob); ob.location = (x, y, z); ob.rotation_euler = (0, 0, rz)
    return ob
T = C_TMP
def _tb(a, b, r=.011, m=None): barra("t", a, b, r, m or M["estrutura_verde"], T, seg=6)

# --- carteira escolar padrao FNDE: mesa com porta-livros + cadeira empilhavel (aluno olha para +y; mesa em y = 0)
def _carteira():
    box("tampo", (.60, .45, .022), (0, 0, .71), M["tampo"], T, bevel=.006)
    box("borda", (.61, .46, .012), (0, 0, .697), M["borda_abs"], T, bevel=.004)
    box("portalivros", (.50, .30, .01), (0, .02, .56), M["grade"], T)
    for sx in (-1, 1):                                          # estrutura em tubo oblongo pintado
        _tb((sx * .27, -.18, 0), (sx * .27, -.18, .70)); _tb((sx * .27, .18, 0), (sx * .27, .18, .70))
        _tb((sx * .27, -.2, .015), (sx * .27, .2, .015)); _tb((sx * .27, -.18, .69), (sx * .27, .18, .69))
    _tb((-.27, .18, .55), (.27, .18, .55))
    # cadeira (atras da mesa)
    box("assento", (.40, .38, .035), (0, -.48, .43), M["cadeira_az"], T, bevel=.02, seg=1)
    box("encosto", (.38, .03, .22), (0, -.69, .72), M["cadeira_az"], T, rot=(-.12, 0, 0), bevel=.012, seg=1)
    for sx in (-1, 1):
        _tb((sx * .19, -.31, 0), (sx * .19, -.31, .42)); _tb((sx * .19, -.66, 0), (sx * .19, -.66, .42))
        _tb((sx * .19, -.66, .42), (sx * .19, -.71, .84)); _tb((sx * .19, -.31, .42), (sx * .19, -.66, .42))
        _tb((sx * .19, -.3, .03), (sx * .19, -.67, .03))
def carteira(nome, x, y, rz=PI / 2, z=None):                   # rz = PI/2: o aluno olha para -x (o quadro)
    return por(nome, "carteira_fnde", _carteira, x, y, FZ if z is None else z, rz, C_MOV)

# --- mesa do professor: estrutura metalica, tampo madeirado com borda e gaveteiro de duas gavetas
def _mesa_prof():
    box("tampo", (1.2, .6, .025), (0, 0, .75), M["mdf_madeira"], T, bevel=.006)
    box("borda", (1.21, .61, .012), (0, 0, .736), M["borda_abs"], T)
    for sx in (-1, 1):
        for sy in (-1, 1): _tb((sx * .56, sy * .26, 0), (sx * .56, sy * .26, .73), .014, M["grafite"])
        _tb((sx * .56, -.26, .05), (sx * .56, .26, .05), .012, M["grafite"])
    box("painel", (1.1, .015, .4), (0, .27, .52), M["mdf_madeira"], T)
    box("gaveteiro", (.4, .52, .36), (.32, 0, .54), M["mdf_madeira"], T, bevel=.004)
    for z in (.62, .46): box("gaveta_frente", (.38, .01, .15), (.32, -.265, z), M["mdf_madeira"], T, bevel=.003); box("puxador", (.12, .02, .015), (.32, -.275, z), M["metal_cromo"], T)
M["grafite"] = mat("Estrutura_Grafite", "#3b3d40", .45, .3)
def mesa_professor(nome, x, y, rz, z=None): return por(nome, "mesa_professor", _mesa_prof, x, y, FZ if z is None else z, rz, C_MOV)

# --- banheiro: vaso de louca com assento, valvula de descarga de parede, cuba oval em bancada de granito,
#     torneira de pressao, mictorio de louca, divisorias de granito sobre pes metalicos, portas laminadas
def _vaso():
    perfil = [(.0, .0), (.12, .0), (.125, .05), (.105, .2), (.15, .33), (.19, .38), (.2, .4), (.165, .405), (.12, .33), (.05, .28), (0, .27)]
    torno("louca", perfil, M["louca"], T, seg=24).scale = (1, 1.35, 1)
    torno("assento", [(.16, .405), (.205, .405), (.205, .425), (.16, .425), (.16, .405)], M["louca"], T, pos=(0, 0, 0), seg=24).scale = (1, 1.3, 1)
    box("caixa_ligacao", (.22, .12, .24), (0, .29, .26), M["louca"], T, bevel=.03)
def _valvula():
    box("placa", (.1, .02, .14), (0, 0, 0), M["metal_cromo"], T, bevel=.006)
    cyl("botao", .025, .025, .02, (0, -.015, .02), M["metal_cromo"], T, rot=(PI / 2, 0, 0), seg=14)
def _cuba():
    torno("cuba", [(.0, -.14), (.1, -.13), (.17, -.08), (.2, .0), (.22, .0), (.22, .01), (.2, .01)], M["louca"], T, seg=24).scale = (1, .78, 1)
    cyl("torneira_corpo", .022, .022, .12, (0, .19, .07), M["metal_cromo"], T, seg=12)
    barra("torneira_bico", (0, .19, .12), (0, .1, .1), .012, M["metal_cromo"], T)
    cyl("torneira_botao", .03, .03, .03, (0, .19, .145), M["metal_cromo"], T, seg=12)
def _mictorio():
    box("corpo", (.38, .3, .62), (0, .0, 0), M["louca"], T, bevel=.09, seg=3)
    box("bacia", (.3, .2, .3), (0, -.06, -.1), M["louca"], T, bevel=.06, seg=2)
    cyl("valvula", .03, .03, .1, (0, .06, .42), M["metal_cromo"], T, seg=12)
def _divisoria(L=1.5, h=1.8):
    box("granito", (.03, L, h), (0, 0, .15 + h / 2), M["granito"], T)
    for sy in (-1, 1): cyl("pe", .015, .015, .15, (0, sy * (L / 2 - .1), .075), M["metal_cromo"], T, seg=8)
def _porta_cabine():
    box("folha", (.6, .025, 1.6), (.3, 0, .25 + .8), M["laminado_azul"], T, bevel=.004)
    box("tranca", (.05, .04, .03), (.55, -.02, 1.05), M["metal_cromo"], T)
    for z in (.4, 1.6): box("dobradica", (.02, .03, .08), (0, 0, z), M["metal_cromo"], T)
def _bebedouro():
    box("corpo", (1.4, .5, .82), (0, 0, .41), M["inox"], T, bevel=.02)
    box("cuba", (1.36, .46, .05), (0, 0, .86), M["inox"], T)
    box("cuba_fundo", (1.2, .32, .02), (0, -.02, .83), M["metal"], T)
    box("espelho", (1.4, .06, .35), (0, .22, 1.04), M["inox"], T, bevel=.01)
    for k in range(3):
        x = -.45 + k * .45
        barra("torneira_jato", (x, .18, .95), (x, .1, 1.0), .012, M["metal_cromo"], T)
        cyl("botao", .028, .028, .04, (x, .19, 1.1), M["metal_cromo"], T, rot=(PI / 2, 0, 0), seg=12)
    box("grelha", (1.0, .02, .2), (0, -.251, .15), M["metal"], T)
    for k in range(8): box("grelha_fenda", (.015, .022, .16), (-.42 + k * .12, -.252, .15), M["preto"], T)

# ---- sala 104 (x 2 .. 12, y 13 .. 19)
QX = 2.0 + .15                                                 # quadro branco na parede oeste (as janelas ficam na parede do fundo)
QUADRO_Y = {"Sala_104": 16.9}                                  # centro de cada quadro branco: o meio das fileiras de carteiras
box("Sala_Quadro", (.04, 3.6, 1.2), (QX, 16.9, FZ + 1.5), M["quadro_branco"], C_TER)
for zq in (.9, 2.1): box("Sala_Quadro_Moldura", (.06, 3.7, .04), (QX + .01, 16.9, FZ + zq), M["metal"], C_SOLTO)
for yq in (15.08, 18.72): box("Sala_Quadro_Moldura", (.06, .04, 1.24), (QX + .01, yq, FZ + 1.5), M["metal"], C_SOLTO)
box("Sala_Quadro_Aparador", (.1, 3.6, .03), (QX + .06, 16.9, FZ + .88), M["metal"], C_SOLTO)
mesa_professor("Sala_Mesa_Professor", 3.4, 18.0, -PI / 2)
for x in (4.6, 6.2, 7.8, 9.4, 11.0):                          # filas de frente para o quadro; faixa livre junto a porta (y 13 .. 14)
    for y in (15.9, 17.1, 18.3):                               # passagem livre junto a porta (y 13 .. 15)
        carteira("Carteira_%.0f_%.0f" % (x * 10, y * 10), x, y)
# ventiladores de parede: secao 6c
box("Sala_Mural", (.03, 2.0, 1.0), (11.86, 16.0, FZ + 1.6), M["cortica"], C_TER)

# ------------------------------------------------------------------ 5. passarela coberta com porticos (projeto-padrao, foto "ft ciep 02")
PW = 6.0
for y0 in range(-36, -2, 5):
    for sx in (-1, 1):
        painel_simples("Passarela_Arco", 5.0, 4.6, 3.8, 3.9, 1.3, -.35, .45, (PX + sx * PW / 2, y0 + 2.5, FZ + 2.3), M["branco_fach"], C_PAS, fundo_aberto=True, rz=PI / 2)
for y in range(-36, -1, 5):
    for sx in (-1, 1):
        box("Passarela_Coluna", (.43, 1.18, 4.6), (PX + sx * PW / 2, y, FZ + 2.3), M["branco_fach"], C_PAS)   # embutida no painel (.45): sem degrau na face
box("Passarela_Cobertura", (PW + .45, 34, .3), (PX, -19.0, FZ + 4.75), M["branco_fach"], C_PAS)   # alinhada com a face dos paineis (sem aba)

# ------------------------------------------------------------------ 6. interativos
def porta(nome, dobradica, rz, m, larg=.88):
    r = vazio(nome, (dobradica[0], dobradica[1], FZ), C_INT, rz)
    box(nome + "_Folha", (larg, .045, 2.08), (larg / 2, 0, 1.04), m, C_INT, r)
    for s in (-1, 1):                                            # maçaneta de alavanca com roseta (padrao das escolas brasileiras)
        cyl(nome + "_Macaneta_Roseta", .028, .028, .012, (larg - .08, s * .029, 1.02), M["metal"], C_INT, r, rot=(PI / 2, 0, 0), seg=12)
        cyl(nome + "_Macaneta_Haste", .009, .009, .04, (larg - .08, s * .05, 1.02), M["metal"], C_INT, r, rot=(PI / 2, 0, 0), seg=8)
        box(nome + "_Macaneta", (.12, .018, .016), (larg - .08 - .05, s * .07, 1.02), M["metal"], C_INT, r, bevel=.006)
    return r
porta("I_Porta_Direcao", (-2.0, 5.0), PI / 2, M["porta_mad"])
porta("I_Porta_Banheiro", (-16.5, YC1), 0, M["porta_azul"])
porta("I_Porta_Sala", (6.5, YC1), 0, M["porta_amarela"])      # porta amarela, como na foto da sala do Tancredo
_PECAS = {}
def peca_glb(nome, arq, pai, mats=None):
    """Modelo pronto do autor (modelos/<arq>), com as pecas filhas do vazio 'pai'. mats: {trecho do nome do material: material
    da cena}. Materiais com imagem ganham o prefixo Modelo_ (o pipeline mantem a UV). Devolve False sem o arquivo."""
    cam = os.path.join(AQUI, "modelos", arq)
    if arq not in _PECAS:
        _PECAS[arq] = []
        if os.path.exists(cam):
            antes = set(bpy.data.objects); bpy.ops.import_scene.gltf(filepath=cam)
            for o in [o for o in bpy.data.objects if o not in antes]:
                if o.type == "MESH":
                    if not o.data.materials: o.data.materials.append(M["preto"])           # pecas sem material (teclas)
                    for i, m in enumerate(o.data.materials):
                        if not m: continue
                        troca = next((v for k_, v in (mats or {}).items() if k_ in m.name), None)
                        if troca: o.data.materials[i] = troca
                        elif m.node_tree and any(nd.type == "TEX_IMAGE" and nd.image for nd in m.node_tree.nodes) and not m.name.startswith("Modelo_"):
                            m.name = "Modelo_%s_%d" % (os.path.splitext(arq)[0], i)
                    _PECAS[arq].append((o.data, o.matrix_world.copy(), o.name))
                bpy.data.objects.remove(o, do_unlink=True)
    if not _PECAS[arq]: return False
    for k_, (me, mw, n_) in enumerate(_PECAS[arq]):
        ob = bpy.data.objects.new("%s_%d" % (nome, k_), me); C_SOLTO.objects.link(ob); ob.parent = pai; ob.matrix_parent_inverse.identity(); ob.matrix_basis = mw
    return True
def notebook_texturas(arq="notebook_cassino.glb", nome="I_Monitor_Cameras_Notebook_Peca"):
    """Como no cassino: o teclado do notebook com a textura da foto (modelos/notebook_teclado_textura.png) projetada de cima
    na base e nas teclas, e a tela acesa com uma imagem; aqui, o mosaico das 4 cameras da escola (gerado uma vez)."""
    pasta = os.path.join(AQUI, "modelos"); f_tec = os.path.join(pasta, "notebook_teclado_textura.png"); f_tela = os.path.join(pasta, "notebook_tela_cameras.png")
    if not os.path.exists(f_tec) or not _PECAS.get(arq): return
    if not os.path.exists(f_tela):                         # mosaico de cameras de seguranca (cinza, com data e hora)
        W, H = 1024, 640; rg = np.random.default_rng(7); a = np.zeros((H, W, 3))
        yy, xx = np.mgrid[0:H // 2, 0:W // 2] / np.array([H // 2, W // 2])[:, None, None]
        for q, (y0, x0) in enumerate(((0, 0), (0, W // 2), (H // 2, 0), (H // 2, W // 2))):
            hz = .42 + .08 * q                                                   # linha do piso
            p_ = np.where(yy > hz, .30 + .25 * (yy - hz), .48 - .15 * yy) + .04 * np.sin(xx * (3 + q))
            p_ = p_ + .03 * rg.random(p_.shape)
            if q in (0, 3): p_[int(hz * H / 2) - 90:int(hz * H / 2), 60 + q * 30:120 + q * 30] = .2       # porta
            if q in (1, 2): p_[int(hz * H / 2) - 60:int(hz * H / 2) - 20, 140:360] = .62                  # janela/balcao
            a[y0:y0 + H // 2, x0:x0 + W // 2] = p_[..., None] * np.array([.95, 1.0, .97])
            a[y0 + 14:y0 + 30, x0 + 16:x0 + 150] = .92; a[y0 + 14:y0 + 30, x0 + W // 2 - 190:x0 + W // 2 - 16] = .92    # CAM e data/hora
            a[y0 + 18:y0 + 26, x0 + 22:x0 + 34] = (.9, .15, .1)                   # ponto vermelho (gravando)
        a[H // 2 - 2:H // 2 + 2] = 0; a[:, W // 2 - 2:W // 2 + 2] = 0
        im = bpy.data.images.new("tmp_tela", W, H, alpha=False); im.pixels.foreach_set(np.dstack([a, np.ones((H, W))])[::-1].astype(np.float32).ravel())
        im.filepath_raw = f_tela; im.file_format = "PNG"; im.save(); bpy.data.images.remove(im)
    def mat_img(n_, f, emit=0.0):
        m = bpy.data.materials.new(n_); nt = m.node_tree; bs = nt.nodes.get("Principled BSDF"); tx = nt.nodes.new("ShaderNodeTexImage")
        tx.image = bpy.data.images.load(f); tx.image.pack(); nt.links.new(tx.outputs["Color"], bs.inputs["Base Color"]); bs.inputs["Roughness"].default_value = .5
        if emit: nt.links.new(tx.outputs["Color"], bs.inputs["Emission Color"]); bs.inputs["Emission Strength"].default_value = emit
        return m
    m_tec, m_tela = mat_img("Modelo_Notebook_Teclado", f_tec), mat_img("Modelo_Notebook_Tela_Cameras", f_tela, 1.4)
    obs = {}
    for k, (me, mw, n_) in enumerate(_PECAS[arq]):
        ob = bpy.data.objects.get("%s_%d" % (nome, k))
        if ob: m2 = me.copy(); m2.transform(mw); ob.data = m2; ob.matrix_basis = Matrix.Identity(4); obs[n_] = ob
    def caixa(ns):
        vs = [v.co for n in ns for v in obs[n].data.vertices]; return Vector([min(v[i] for v in vs) for i in range(3)]), Vector([max(v[i] for v in vs) for i in range(3)])
    n_base = next((n for n in obs if n.startswith("I_Notebook_Base")), None); n_acesa = next((n for n in obs if "Tela_Acesa" in n), None)
    if not (n_base and n_acesa): return
    b0, b1 = caixa([n_base]); a0, a1 = caixa([n_acesa])
    uv_tec = lambda c: ((b1.y - c.y) / (b1.y - b0.y), (c.x - b0.x) / (b1.x - b0.x))
    uv_tela = lambda c: ((a1.y - c.y) / (a1.y - a0.y), (c.z - a0.z) / (a1.z - a0.z))
    for n, ob in obs.items():
        if n == n_acesa: m_, uv, teste = m_tela, uv_tela, lambda f: f.normal.x < -.3
        elif n == n_base or not n.startswith("I_Notebook"): m_, uv, teste = m_tec, uv_tec, lambda f: f.normal.z > .5
        else: continue
        me = ob.data; me.materials.append(m_); i_ = len(me.materials) - 1
        bm = bmesh.new(); bm.from_mesh(me); uvl = bm.loops.layers.uv.active or bm.loops.layers.uv.new("UVMap")
        for f in bm.faces:
            if teste(f):
                f.material_index = i_
                for lp in f.loops: lp[uvl].uv = uv(lp.vert.co)
        bm.to_mesh(me); bm.free()
def item(nome, pos, rz=0.0): return vazio(nome, pos, C_INT, rz)
r = item("I_Celular_Print", (2.75, 6.95, FZ + .772), .4)
box("I_Celular_Print_Corpo", (.075, .155, .009), (0, 0, .0045), M["preto"], C_INT, r, bevel=.004)
box("I_Celular_Print_Tela", (.068, .145, .002), (0, 0, .0095), M["tela"], C_INT, r)
r = item("I_Monitor_Cameras", (1.85, 7.2, FZ + .77), 0)
# notebook do autor (o do cassino: modelos/notebook_cassino.glb), no lugar do monitor; a tela fica no lado +x do modelo
# e o vazio gira para ela ficar virada para a cadeira da diretora (+y). A tela acesa mostra a imagem das cameras.
rn = vazio("I_Monitor_Cameras_Notebook", (0, 0, 0), C_INT, -PI / 2, parent=r)
if not peca_glb("I_Monitor_Cameras_Notebook_Peca", "notebook_cassino.glb", rn, {"Tela_Acesa": M["tela"], "Metal_Escovado": M["metal"]}):
    box("I_Monitor_Cameras_Tela", (.55, .04, .34), (0, 0, .25), M["preto"], C_INT, r)
    quadro("I_Monitor_Cameras_Imagem", (0, .025, .25), "+y", .5, .3, M["tela"], C_INT, r)
else: notebook_texturas()
box("I_Monitor_Cameras_DVR", (.36, .26, .06), (.45, 0, .03), M["preto"], C_INT, r)
r = item("I_Pasta_Frequencia", (-8.55, 7.2, FZ + 1.09), PI / 2 + .1)
box("I_Pasta_Frequencia_Capa", (.32, .24, .03), (0, 0, .015), M["peit_verm"], C_INT, r)
r = item("I_Livro_Ocorrencias", (2.15, 6.75, FZ + .77), -.2)
box("I_Livro_Ocorrencias_Capa", (.3, .21, .035), (0, 0, .018), M["preto"], C_INT, r)
r = item("I_Mochila", (-13.4, 18.3, FZ), .3)
box("I_Mochila_Corpo", (.32, .18, .42), (0, 0, .21), M["mochila"], C_INT, r, bevel=.05)
box("I_Mochila_Bolso", (.24, .05, .18), (0, -.1, .14), M["mochila2"], C_INT, r, bevel=.02)
r = item("I_Telefone", (-8.55, 5.6, FZ + 1.09), PI / 2)
box("I_Telefone_Base", (.2, .22, .06), (0, 0, .03), M["branco"], C_INT, r, bevel=.01)
box("I_Telefone_Fone", (.05, .2, .045), (-.05, 0, .075), M["branco"], C_INT, r, bevel=.015)

# ------------------------------------------------------------------ 6b. acessorios de escola publica brasileira
def lixeira(nome, x, y, rz, m, rotulo=None, alt=.68, r=.21, col=None):
    """Lixeira plastica de 50 L com tampa basculante (vai-e-vem), como as de coleta seletiva das escolas."""
    col = col or C_SOLTO; rr = vazio(nome, (x, y, FZ), col, rz)
    torno(nome + "_Corpo", [(0, .02), (r * .86, .02), (r, alt * .92), (r * 1.06, alt * .93), (r * 1.06, alt * .97), (r * .97, alt * .97)], m, col, rr, seg=20)
    torno(nome + "_Tampa", [(r * 1.04, alt * .97), (r * 1.04, alt), (r * .7, alt + .09), (0, alt + .11)], m, col, rr, seg=20)
    box(nome + "_Tampa_Basculante", (r * 1.0, .03, .12), (0, -r * .55, alt + .05), M["preto"], col, rr, rot=(.6, 0, 0))
    if rotulo: texto(nome + "_Rotulo", rotulo, .045, (0, -r * .97, alt * .62), "-y", M["texto_br"], col, rr)
    return rr
def torno(name, perfil, mats, col, parent=None, pos=(0, 0, 0), rot=(0, 0, 0), seg=24):
    bm = bmesh.new(); aneis = []
    for k in range(seg):
        a = 2 * PI * k / seg; aneis.append([bm.verts.new((rr * math.cos(a), rr * math.sin(a), z)) for rr, z in perfil])
    for k in range(seg):
        A, Bn = aneis[k], aneis[(k + 1) % seg]
        for i in range(len(perfil) - 1):
            try: bm.faces.new((A[i], Bn[i], Bn[i + 1], A[i + 1]))
            except ValueError: pass
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5); bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return finish(name, bm, pos, mats, col, parent, rot, smooth=True)
def coleta_seletiva(nome, x, y, rz):
    """Conjunto de 4 lixeiras de coleta seletiva (papel, plastico, vidro, metal) num suporte de tubo metalico."""
    r = vazio(nome, (x, y, FZ), C_SOLTO, rz)
    for k, (m, rot) in enumerate((("lix_azul", "PAPEL"), ("lix_verm", "PLÁSTICO"), ("lix_verde", "VIDRO"), ("lix_amar", "METAL"))):
        lx = (k - 1.5) * .5
        rr = lixeira(nome + "_" + rot, 0, 0, 0, M[m], rot); rr.parent = r; rr.location = (lx, 0, 0)
    for sx in (-1, 1): box(nome + "_Suporte_Pe", (.04, .04, .8), (sx * 1.02, .12, .4), M["metal"], C_SOLTO, r)
    box(nome + "_Suporte_Barra", (2.08, .03, .03), (0, .12, .55), M["metal"], C_SOLTO, r)
    bloqueio("Bloqueio_" + nome, (2.1, .5, .8), (x, y, FZ + .4))          # uma caixa so para a colisao (fica dentro das lixeiras)
# (conjuntos de coleta seletiva retirados a pedido do autor)
for nome, x, y, rz, m in (("Cesto_Sala", 2.5, 13.45, 0, "lix_cinza"), ("Cesto_Direcao", 5.6, 9.5, -PI / 2, "lix_cinza")):      # (cesto da recepcao retirado a pedido do autor)
    lixeira(nome, x, y, rz, M[m], alt=.42, r=.15)
lixeira("Lixeira_Pedal_Banheiro", -19.6, 17.8, PI / 2, M["branco"], alt=.48, r=.16)
# tambor de 200 L pintado, usado como lixeira no patio
# (tambores retirados a pedido do autor)
# extintores: na parede, com placa vermelha e demarcacao no piso (vermelho com borda amarela, como nas escolas)
M["extintor_corpo"] = mat("Extintor_Vermelho", "#c4161c", .35, .2)
EXTINTORES = {}
def extintor(nome, x, y, virado, z0=FZ):
    """Extintor de po quimico (padrao brasileiro) pendurado na parede em suporte, alca a ~1,6 m; placa e demarcacao no piso."""
    du = {"-y": (0, -1), "+y": (0, 1), "-x": (-1, 0), "+x": (1, 0)}[virado]; EXTINTORES[nome] = (x, y, du)      # (x, y) = face da parede
    rz = {"-y": 0, "+y": PI, "-x": -PI / 2, "+x": PI / 2}[virado]
    r = vazio(nome, (x + du[0] * .13, y + du[1] * .13, z0 + 1.0), C_SOLTO, rz + PI)
    torno(nome + "_Corpo", [(0, 0), (.075, 0), (.08, .02), (.08, .42), (.06, .48), (.02, .5), (0, .5)], M["extintor_corpo"], C_SOLTO, r, seg=16)
    cyl(nome + "_Valvula", .022, .022, .07, (0, 0, .535), M["metal_cromo"], C_SOLTO, r, seg=10)
    box(nome + "_Gatilho", (.03, .14, .015), (0, -.04, .58), M["preto"], C_SOLTO, r)
    box(nome + "_Alca", (.03, .12, .015), (0, -.03, .555), M["metal_cromo"], C_SOLTO, r)
    barra(nome + "_Mangueira", (0, .03, .55), (0, .1, .35), .011, M["preto"], C_SOLTO, r, seg=6)
    barra(nome + "_Mangueira", (0, .1, .35), (0, .095, .12), .011, M["preto"], C_SOLTO, r, seg=6)
    box(nome + "_Rotulo", (.1, .004, .14), (0, -.081, .25), M["papel"], C_SOLTO, r)
    box(nome + "_Suporte", (.06, .02, .12), (0, .09, .4), M["metal"], C_SOLTO, r)
    box(nome + "_Placa", (.3 if du[1] else .012, .012 if du[1] else .3, .4), (x + du[0] * .01, y + du[1] * .01, z0 + 1.95), M["extintor_placa"], C_SOLTO)
    texto(nome + "_Placa_Texto", "EXTINTOR", .045, (x + du[0] * .02, y + du[1] * .02, z0 + 1.95), virado, M["texto_br"], C_SOLTO)
    cx, cy = x + du[0] * .5, y + du[1] * .5
    zp = z0 + (.008 if z0 == FZ else .028)                      # logo acima do piso de cada andar
    box(nome + "_Piso_Borda", (1.0, 1.0, .004), (cx, cy, zp), M["faixa_am"], C_SOLTO)
    box(nome + "_Piso", (.8, .8, .006), (cx, cy, zp + .001), M["extintor_placa"], C_SOLTO)
extintor("Extintor_Corredor_A", -3.5, YC1 - .13, "-y")
extintor("Extintor_Corredor_B", 14.0, YC0 + .13, "+y")
extintor("Extintor_Recepcao", -9.87, 8.6, "+x")
# caixa de hidrante no corredor
box("Hidrante_Caixa", (.8, .2, .95), (-0.2, YC1 - .2, FZ + 1.35), M["hidrante"], C_SOLTO)
box("Hidrante_Vidro", (.6, .02, .6), (-0.2, YC1 - .31, FZ + 1.4), M["vidro"], C_SOLTO)
texto("Hidrante_Texto", "INCÊNDIO", .07, (-0.2, YC1 - .33, FZ + 1.75), "-y", M["texto_br"], C_SOLTO)
# (placas verdes de saida retiradas a pedido do autor)
# cameras de seguranca
for k, (x, y, z, rz) in enumerate(((BX0 + .3, 11.5, PD - .15, PI / 2),      # (a da galeria da entrada saiu: flutuava sob o arco - pedido do autor, 01/12)
                                    (BX1 - .3, 11.5, PD - .15, -PI / 2), (PX + 3.25, -38.0, 2.95, 0))):      # as do corredor com a lente para dentro
    modelo_ph("Camera_Seguranca_%d" % k, "security_camera_01", (x, y, FZ + z - .25), rz, C_SOLTO, alt=.25)
# ar-condicionado split (direcao, recepcao, sala 104)
for k, (x, y, rz) in enumerate(((3.5, YC0 - .1, PI), (-6.0, YC0 - .1, PI), (11.9, 16.0, PI / 2))):
    # evaporadora de parede do autor (a mesma do cassino: modelos/ar_split_realista.glb). O modelo tem as costas em y = 0
    # e a frente para +y; o vazio gira para a frente ficar para dentro da sala. Sem o arquivo, cai na caixa simples.
    r = vazio("Split_%d" % k, (x, y, FZ + 2.55), C_SOLTO, rz)
    if not peca_glb("Split_%d_Autor" % k, "ar_split_realista.glb", r):
        box("Split_%d_Corpo" % k, (.9, .22, .3), (0, .11, 0), M["split"], C_SOLTO, r, bevel=.03)
# bebedouro industrial de inox (4 torneiras) na galeria, junto a parede do bloco
# --- banheiro masculino (x -20 .. -12, y 13 .. 19): azulejo ate 1,8 m, bancada de granito com 3 cubas, mictorios, 3 cabines
box("Banheiro_Azulejo_Fundo", (7.8, .03, 1.8), (-16, BY1 - .14, FZ + .9), M["azulejo"], C_TER)
box("Banheiro_Azulejo_Lado", (.03, 5.8, 1.8), (-19.86, 16.0, FZ + .9), M["azulejo"], C_TER)
# bancada de granito com recorte para cuba de embutir (pedra em faixas em volta dos recortes)
box("Banheiro_Bancada", (.165, 2.7, .03), (-19.7725, 15.0, FZ + .84), M["granito"], C_MOV)
box("Banheiro_Bancada", (.165, 2.7, .03), (-19.3875, 15.0, FZ + .84), M["granito"], C_MOV)
for ya, yb in ((13.65, 13.96), (14.24, 14.86), (15.14, 15.76), (16.04, 16.35)):
    box("Banheiro_Bancada", (.22, yb - ya, .03), (-19.58, (ya + yb) / 2, FZ + .84), M["granito"], C_MOV)
box("Banheiro_Bancada_Rodabanca", (.02, 2.7, .1), (-19.845, 15.0, FZ + .9), M["granito"], C_MOV)
box("Banheiro_Bancada_Saia", (.03, 2.7, .12), (-19.3, 15.0, FZ + .78), M["granito"], C_MOV)
for k in range(3): por("Banheiro_Cuba", "cuba_torneira", _cuba, -19.58, 14.1 + k * .9, FZ + .84, PI / 2, C_MOV)
box("Banheiro_Espelho", (.02, 2.6, .8), (-19.83, 15.0, FZ + 1.55), M["vidro_porta"], C_SOLTO)
box("Banheiro_Espelho_Moldura", (.025, 2.64, .84), (-19.845, 15.0, FZ + 1.55), M["metal"], C_SOLTO)
box("Banheiro_Saboneteira", (.08, .1, .18), (-19.8, 16.7, FZ + 1.2), M["branco"], C_SOLTO, bevel=.01)
box("Banheiro_Papeleira_Toalha", (.1, .3, .38), (-19.78, 17.2, FZ + 1.25), M["branco"], C_SOLTO, bevel=.015)
for k in range(2): por("Banheiro_Mictorio", "mictorio", _mictorio, -17.6 + k * .7, YC1 + .3, FZ + .85, PI, C_MOV)
for k in range(3):                                              # cabines: vaso, valvula de descarga, divisorias e porta
    x = -15.6 + k * 1.2
    por("Banheiro_Vaso", "vaso", _vaso, x, 18.5, FZ, 0, C_MOV)
    por("Banheiro_Valvula", "valvula", _valvula, x, BY1 - .17, FZ + 1.05, 0, C_SOLTO)
    por("Banheiro_Divisoria", "divisoria", _divisoria, x - .6, 18.2, FZ, 0, C_TER)
    por("Banheiro_Porta_Cabine", "porta_cabine", _porta_cabine, x - .57, 17.45, FZ, -.6, C_SOLTO)       # porta entreaberta
    box("Banheiro_Cabine_Frente", (.52, .03, 1.8), (x + .32, 17.45, FZ + 1.05), M["granito"], C_TER)
por("Banheiro_Divisoria", "divisoria", _divisoria, -12.6, 18.2, FZ, 0, C_TER)
lixeira("Banheiro_Lixeira", -13.0, 13.4, 0, M["branco"], alt=.45, r=.15)
modelo_ph("Banheiro_Placa_Piso", "WetFloorSign_01", (-17.5, 14.6, FZ), .5, C_SOLTO, alt=.6)
por("Bebedouro", "bebedouro", _bebedouro, -2.5, BY0 - .35, FZ, 0, C_MOV)        # na parede lisa da galeria (antes ficava embaixo da janela gradeada)
# grades nas janelas do terreo do bloco (muito comuns em escolas publicas)
for y, divs in ((BY0, (-10.0, -2.0, 6.0)), (BY1, (-12.0, -6.0, 2.0, 12.0))):
    for v0, v1, zb, zt in janelas_frente(BX0, BX1, None, divs):
        if zb < .5: continue
        xa = BX0 + v0; off = -.16 if y == BY0 else .16
        if y == BY0 and xa < -6.3 and xa + (v1 - v0) > -8.7: continue      # sem grade na entrada da recepcao
        for k in range(int((v1 - v0) / .15) + 1):
            box("Janela_Gradil_Barra", (.016, .016, zt - zb), (xa + k * .15, y + off, FZ + (zb + zt) / 2), M["grade"], C_SOLTO)
        for z in (zb + .05, zt - .05): box("Janela_Gradil_Tubo", (v1 - v0, .03, .03), (xa + (v1 - v0) / 2, y + off, FZ + z), M["grade"], C_SOLTO)
# (tubos de descida de agua na fachada removidos a pedido do autor)

# ------------------------------------------------------------------ 4b. rampa e 1o pavimento (acessivel)
# Rampa em zigue-zague nos pilotis (marca dos CIEPs): dois lancos de 10 m e patamar, inclinacao ~17% (adaptada para VR;
# a norma pede rampas mais suaves - medidas ESTIMADAS). Chega ao 1o pavimento por um vao na laje, com guarda-corpo.
# 1o pavimento (projeto-padrao, PRO192-ALB-107.03): corredor central y 9,5 .. 12,5; salas de 10 x 9 m (~90 m2, o desenho
# anota "aulas 87,5 m2"). Trecho acessivel x 10 .. 40: salas 201, 202, 203 na frente, sala 204 nos fundos e o hall da rampa.
C_PAV = collection("11_Pavimento_1")
P1Z = Z1                                       # piso do 1o pavimento
PD1 = PISO - .35                               # pe-direito livre
PX0, PX1 = 10.0, 40.0                          # trecho acessivel
PC0, PC1 = 9.5, 12.5                           # corredor
RX0, RX1, RY0, RY1 = 24.5, 34.5, 13.0, 19.0    # rampa: lancos de x 24,5 a 34,5; patamar em x 34,5 .. 36,3
HX0, HX1, HY0, HY1 = 24.5, 36.3, 12.7, 19.4    # vao na laje
ang = math.atan((PISO / 2) / (RX1 - RX0))
def prisma(nome, x0, x1, y0, y1, zb0, zb1, zt0, zt1, m, col):
    """Parede com base e topo inclinados (pontas verticais): guarda-corpo e parede central que acompanham a rampa."""
    v = [(x0, y0, zb0), (x1, y0, zb1), (x1, y1, zb1), (x0, y1, zb0), (x0, y0, zt0), (x1, y0, zt1), (x1, y1, zt1), (x0, y1, zt0)]
    malha(nome, v, [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (2, 3, 7, 6), (1, 2, 6, 5), (3, 0, 4, 7)], m, col)
MEIO = (RY0 + RY1) / 2                                          # parede central entre os lancos (y 15,9 .. 16,1)
LA0, LA1, LB0, LB1 = RY0, MEIO - .1, MEIO + .1, RY1              # lanco A (sobe para +x) e lanco B (sobe para -x), 2,9 m cada
def z_a(x): return FZ + (x - RX0) / (RX1 - RX0) * PISO / 2       # piso do lanco A
def z_b(x): return FZ + PISO / 2 + (RX1 - x) / (RX1 - RX0) * PISO / 2
def lanco(nome, y0, y1, sobe_x):
    zc = FZ + (PISO / 4 if sobe_x else 3 * PISO / 4)
    box(nome, ((RX1 - RX0) / math.cos(ang), y1 - y0, .2), ((RX0 + RX1) / 2, (y0 + y1) / 2, zc - .1 / math.cos(ang)), M["piso_pilotis"], C_GAL, rot=(0, -ang if sobe_x else ang, 0))
lanco("Rampa_Lanco_A", LA0, LA1, True)
lanco("Rampa_Lanco_B", LB0, LB1, False)
T_GC = .12                                                      # guarda-corpo de concreto, 1,10 m acima do piso
prisma("Rampa_Guarda_Corpo_A", RX0, RX1, LA0 - T_GC, LA0, z_a(RX0) - .25, z_a(RX1) - .25, z_a(RX0) + 1.1, z_a(RX1) + 1.1, M["parede_az"], C_GAL)
prisma("Rampa_Guarda_Corpo_B", RX0, RX1, LB1, LB1 + T_GC, z_b(RX0) - .25, z_b(RX1) - .25, z_b(RX0) + 1.1, z_b(RX1) + 1.1, M["parede_az"], C_GAL)
# entre os lances: cada lance tem o proprio guarda-corpo, 1,10 m acima do seu piso (como nas rampas de CIEP); entre os dois fica aberto
# cada lanco com o seu guarda-corpo (como antes); 10 cm cada, encostados em MEIO: nao se sobrepoem mais (antes 4 cm piscavam)
prisma("Rampa_Guarda_Corpo_Centro_A", RX0, RX1, LA1, MEIO, FZ, FZ, z_a(RX0) + 1.1, z_a(RX1) + 1.1, M["parede_az"], C_GAL)
prisma("Rampa_Guarda_Corpo_Centro_B", RX0, RX1, MEIO, LB0, z_b(RX0) - .25, z_b(RX1) - .25, z_b(RX0) + 1.1, z_b(RX1) + 1.1, M["parede_az"], C_GAL)
for k in (1, 2):                                                # pilares sob o lanco B (ele fica alto perto do 1o andar)
    xp = RX0 + k * (RX1 - RX0) / 3
    box("Rampa_Lanco_B_Coluna", (.3, .3, z_b(xp) - .25 - FZ), (xp, (LB0 + LB1) / 2, FZ + (z_b(xp) - .25 - FZ) / 2), M["branco_fach"], C_GAL)
ZP = FZ + PISO / 2                                              # patamar: piso e guarda-corpo continuo em U (sul, leste, norte)
box("Rampa_Patamar", (HX1 - RX1, RY1 - RY0, .25), ((RX1 + HX1) / 2, MEIO, ZP - .125), M["piso_pilotis"], C_GAL)
box("Rampa_Patamar_Guarda_Corpo", (T_GC, RY1 - RY0 + 2 * T_GC, 1.35), (HX1 + T_GC / 2, MEIO, ZP + 1.1 - .675), M["parede_az"], C_GAL)
for nome, y in (("Rampa_Patamar_Guarda_Corpo_Sul", RY0 - T_GC / 2), ("Rampa_Patamar_Guarda_Corpo_Norte", RY1 + T_GC / 2)):
    box(nome, (HX1 - RX1, T_GC, 1.35), ((RX1 + HX1) / 2, y, ZP + 1.1 - .675), M["parede_az"], C_GAL)
# como nas fotos de rampas de CIEP: paredes pintadas na cor da barra, corrimao tubular pintado dos dois lados de cada lanco
# (a ~0,85 m do piso, preso na parede por suportes) e faixa amarela de seguranca no inicio e no fim da rampa
M["corrimao"] = mat("Corrimao_Galvanizado", "#a7abaf", .35, .8)
for nome, yw, sgn, zf_ in (("A_Sul", LA0, 1, z_a), ("A_Centro", LA1, -1, z_a), ("B_Centro", LB0, 1, z_b), ("B_Norte", LB1, -1, z_b)):
    yr = yw + sgn * .07
    barra("Rampa_Corrimao_" + nome, (RX0 + .15, yr, zf_(RX0 + .15) + .85), (RX1 - .15, yr, zf_(RX1 - .15) + .85), .022, M["corrimao"], C_SOLTO, seg=8)
    for k in range(6):
        x = RX0 + .4 + k * (RX1 - RX0 - .8) / 5
        box("Rampa_Corrimao_Suporte", (.03, .07, .03), (x, yw + sgn * .035, zf_(x) + .85), M["corrimao"], C_SOLTO)
M["faixa_seg"] = M.get("faixa_am") or mat("Faixa_Seguranca_Amarela", "#e2b62a", .6)
box("Rampa_Faixa_Seguranca", (.3, LA1 - LA0, .006), (RX0 - .2, (LA0 + LA1) / 2, FZ + .003), M["faixa_seg"], C_SOLTO)
box("Rampa_Faixa_Seguranca", (.3, LB1 - LB0, .006), (RX0 - .2, (LB0 + LB1) / 2, P1Z + .028), M["faixa_seg"], C_SOLTO)
box("Rampa_Patamar_Pilar", (.4, .4, PISO / 2 - .25), (HX1 - .3, MEIO, FZ + (PISO / 2 - .25) / 2), M["branco_fach"], C_GAL)
HX1, HY0, HY1 = HX1 + T_GC, RY0 - T_GC, RY1 + T_GC          # vao da laje = face externa das paredes da rampa (sem fresta)
# laje do 1o pavimento com o vao da rampa (substitui a laje inteira)
for nome, x0, x1, y0, y1 in (("Laje_1_O", X0, HX0, 0, PROF), ("Laje_1_L", HX1, X1, 0, PROF), ("Laje_1_M_Frente", HX0, HX1, 0, HY0), ("Laje_1_M_Fundos", HX0, HX1, HY1, PROF)):
    box(nome, (x1 - x0, y1 - y0, .35), ((x0 + x1) / 2, (y0 + y1) / 2, Z1 - .175), M["pilotis"], C_FAC)
# guarda-corpo em volta do vao (fica aberto onde o lanco B chega, x = 24,5, y 16,1 .. 19)
ZB, ZT = Z1 - .35, P1Z + 1.1                                     # do fundo da laje ate 1,10 m acima do piso: cobre a borda e continua a parede da rampa
for nome, tam, pos in (("Vao_Guarda_Corpo_Frente", (HX1 - T_GC - HX0, T_GC, ZT - ZB), ((HX0 + HX1 - T_GC) / 2, HY0 + T_GC / 2, (ZB + ZT) / 2)),
                       ("Vao_Guarda_Corpo_Fundos", (HX1 - T_GC - HX0, T_GC, ZT - ZB), ((HX0 + HX1 - T_GC) / 2, HY1 - T_GC / 2, (ZB + ZT) / 2)),
                       ("Vao_Guarda_Corpo_Leste", (T_GC, HY1 - HY0, ZT - ZB), (HX1 - T_GC / 2, (HY0 + HY1) / 2, (ZB + ZT) / 2)),
                       ("Vao_Guarda_Corpo_Oeste", (T_GC, LB0 - 2 * T_GC - HY0, ZT - ZB), (HX0 + T_GC / 2, (HY0 + T_GC + LB0 - T_GC) / 2, (ZB + ZT) / 2))):
    box(nome, tam, pos, M["parede_az"], C_PAV)
# piso e forro do trecho acessivel (2 mm acima da laje: lightmap proprio)
for nome, x0, x1, y0, y1 in (("Piso_Pav1_A", PX0, HX0, .17, PROF - .17), ("Piso_Pav1_B", HX1, PX1, .17, PROF - .17), ("Piso_Pav1_C", HX0, HX1, .17, HY0), ("Piso_Pav1_D", HX0, HX1, HY1, PROF - .17)):
    box(nome, (x1 - x0, y1 - y0, .02), ((x0 + x1) / 2, (y0 + y1) / 2, P1Z + .011), M["piso"], C_PAV)
box("Piso_Corredor_Pav1", (PX1 - PX0, PC1 - PC0, .004), ((PX0 + PX1) / 2, (PC0 + PC1) / 2, P1Z + .023), M["piso_corredor"], C_PAV)
box("Forro_Pav1", (PX1 - PX0, PROF - .34, .02), ((PX0 + PX1) / 2, PROF / 2, Z2 - .35 - .02), M["laje"], C_PAV)
# paredes do 1o pavimento
BAR1 = (M["barra_az"], (1,), 1.4); BAR1n = (M["barra_az"], (-1,), 1.4)
portas_f = [(14.5, 15.4), (24.5, 25.4), (34.5, 35.4)]
parede("Pav1_Corredor_Frente", (PX0, PC0), (PX1, PC0), M["parede"], C_PAV, vaos=[(a - PX0, b - PX0, 0, 2.1) for a, b in portas_f], h=PD1, z0=P1Z, barra=BAR1)
parede("Pav1_Corredor_Fundos", (PX0, PC1), (20.0, PC1), M["parede"], C_PAV, vaos=[(14.5 - PX0, 15.4 - PX0, 0, 2.1)], h=PD1, z0=P1Z, barra=BAR1n)
for x in (20.0, 30.0):
    parede("Pav1_Divisoria_Frente", (x, .17), (x, PC0), M["parede"], C_PAV, h=PD1, z0=P1Z, ext=0.0)
parede("Pav1_Divisoria_Fundos", (20.0, PC1), (20.0, PROF - .17), M["parede"], C_PAV, h=PD1, z0=P1Z, ext=0.0)
for x in (PX0, PX1):
    parede("Pav1_Ponta", (x, .17), (x, PROF - .17), M["parede"], C_PAV, vaos=[(PC0 + .4 - .17, PC1 - .4 - .17, 0, 2.2)], h=PD1, z0=P1Z, t=.25)
    box("Pav1_Porta_Corta_Fogo", (.06, 2.2, 2.2), (x, (PC0 + PC1) / 2, P1Z + 1.1), M["porta_ferro"], C_PAV)
for (a, b), nome in zip(portas_f, ("SALA 201", "SALA 202", "SALA 203")):

    sl = _slug(nome); PLACAS_PORTA["Pav1_Placa_" + sl] = (sl, "+y")
    box("Pav1_Placa_" + sl, (.8, .02, .2), ((a + b) / 2, PC0 + .11, P1Z + 2.3), M["branco"], C_SOLTO)
    texto("Pav1_Placa_" + sl + "_Texto", nome, .09, ((a + b) / 2, PC0 + .122, P1Z + 2.3), "+y", M["texto_pr"], C_SOLTO)
PLACAS_PORTA["Pav1_Placa_sala_204"] = ("sala_204", "-y")
box("Pav1_Placa_sala_204", (.8, .02, .2), (14.95, PC1 - .11, P1Z + 2.3), M["branco"], C_SOLTO)
texto("Pav1_Placa_sala_204_Texto", "SALA 204", .09, (14.95, PC1 - .122, P1Z + 2.3), "-y", M["texto_pr"], C_SOLTO)
# luminaria regua LED de sobrepor (como a do bar no cassino): corpo fino de aluminio, difusor branco aceso embaixo
# e tampas cinza nas pontas. ztopo = altura do teto/forro; ao_longo_x = comprimento no eixo X.
M.update({"lum_corpo": mat("Luminaria_Corpo_Aluminio", "#b9bdc2", .35, .6), "lum_tampa": mat("Luminaria_Tampa_Cinza", "#8d9196", .45, .3)})
def luminaria(nome, x, y, ztopo, col, comp=1.25, ao_longo_x=True):
    if ao_longo_x:
        box(nome + "_Luz_Corpo", (comp, .055, .03), (x, y, ztopo - .015), M["lum_corpo"], col, bevel=.004)
        cyl(nome + "_Luz_Difusor", .022, .022, comp - .04, (x, y, ztopo - .034), M["lamp_f"], col, rot=(0, PI / 2, 0), seg=10)
        for sx in (-1, 1): box(nome + "_Luz_Tampa", (.03, .066, .05), (x + sx * (comp / 2 - .005), y, ztopo - .025), M["lum_tampa"], col, bevel=.005)
    else:
        box(nome + "_Luz_Corpo", (.055, comp, .03), (x, y, ztopo - .015), M["lum_corpo"], col, bevel=.004)
        cyl(nome + "_Luz_Difusor", .022, .022, comp - .04, (x, y, ztopo - .034), M["lamp_f"], col, rot=(PI / 2, 0, 0), seg=10)
        for sy in (-1, 1): box(nome + "_Luz_Tampa", (.066, .03, .05), (x, y + sy * (comp / 2 - .005), ztopo - .025), M["lum_tampa"], col, bevel=.005)

# salas: carteiras viradas para o quadro (parede lateral), mesa do professor, ventiladores, quadro branco
def sala_aula(nome, x0, x1, y0, y1, frente_y):
    global QUADRO_Y
    """Sala com quadro na parede x0 e carteiras viradas para ele."""
    _rb = random.Random(nome)
    qx = x0 + .14
    ys = [y0 + 1.6 + k * 1.25 for k in range(int((y1 - y0 - 2.4) / 1.25) + 1)]
    ys = ys[:-1] if abs(frente_y - y1) < abs(frente_y - y0) else ys[1:]      # passagem livre junto a porta
    yc = QUADRO_Y[nome] = (ys[0] + ys[-1]) / 2                                 # quadro centrado nas fileiras de carteiras
    box(nome + "_Quadro", (.04, 3.6, 1.2), (qx, yc, P1Z + 1.5), M["quadro_branco"], C_PAV)
    for zq in (.9, 2.1): box(nome + "_Quadro_Moldura", (.06, 3.7, .04), (qx + .01, yc, P1Z + zq), M["metal"], C_SOLTO)
    mesa_professor(nome + "_Mesa_Professor", x0 + 1.4, yc + 2.2, -PI / 2, z=P1Z)
    for x in [x0 + 2.8 + k * 1.5 for k in range(5)]:
        for y in ys:
            _c = carteira(nome + "_Carteira", x, y, z=P1Z)                   # levemente fora de fila (sala usada, nao recem-arrumada)
            _c.location.x += _rb.uniform(-.035, .035); _c.location.y += _rb.uniform(-.04, .04); _c.rotation_euler.z += _rb.uniform(-.07, .07)
    # ventiladores de parede (detalhes_sala), como na foto do Tancredo
    for x in (x0 + 3.3, x0 + 6.7):
        for y in (y0 + 2.2, y1 - 2.2):
            luminaria(nome, x, y, P1Z + PD1, C_PAV)
            luz(nome + "_Luz", "POINT", 38, "#eaf2ff", (x, y, P1Z + PD1 - .4), C_LUZ, shadow_soft_size=.3)
sala_aula("Sala_201", 10.0, 20.0, .5, PC0, PC0 - .4)
sala_aula("Sala_202", 20.0, 30.0, .5, PC0, PC0 - .4)
sala_aula("Sala_203", 30.0, 40.0, .5, PC0, PC0 - .4)
sala_aula("Sala_204", 10.0, 20.0, PC1, PROF - .5, PC1 + .4)
for x in range(12, 40, 5):
    luminaria("Pav1_Corredor_%d" % x, x, (PC0 + PC1) / 2, P1Z + PD1, C_PAV)
    luz("Pav1_Corredor_Luz", "POINT", 30, "#eaf2ff", (x, (PC0 + PC1) / 2, P1Z + PD1 - .4), C_LUZ, shadow_soft_size=.3)
extintor("Extintor_Pav1", 22.0, PC0 + .13, "+y", z0=P1Z)
# volume fechado do restante dos pavimentos superiores (fora do trecho acessivel)
box("Pav1_Volume_O", (PX0 - X0 - .4, PROF - 1.6, PISO - .6), ((X0 + .2 + PX0 - .2) / 2, PROF / 2, (Z1 + Z2) / 2), M["escuro"], C_FAC)
box("Pav1_Volume_L", (X1 - PX1 - .4, PROF - 1.6, PISO - .6), ((PX1 + .2 + X1 - .2) / 2, PROF / 2, (Z1 + Z2) / 2), M["escuro"], C_FAC)
box("Pav2_Volume", (X1 - X0 - .8, PROF - 1.6, PISO - .6), ((X0 + X1) / 2, PROF / 2, (Z2 + Z3) / 2), M["escuro"], C_FAC)

# ------------------------------------------------------------------ 6c. fidelidade ao CIEP real (fotos da Agencia Brasil, 2025)
# --- vigas pre-moldadas aparentes no teto dos pilotis e das galerias (nervuras a cada 1,25 m)
for k in range(int((X1 - X0) / 2.5) + 1):                      # uma viga a cada 2,5 m (antes 1,25 m: muitas, a pedido do autor)
    x = X0 + k * 2.5
    trechos = [(0.3, PROF - .3)] if not (BX0 - .1 < x < BX1 + .1) else [(0.3, BY0 - .1), (BY1 + .1, PROF - .3)]   # sobre o bloco fechado ha forro
    if HX0 - .2 < x < HX1 + .2: trechos = [(a, min(b, HY0 - .2)) for a, b in trechos if a < HY0 - .2] + [(max(a, HY1 + .2), b) for a, b in trechos if b > HY1 + .2]
    if -47.2 < x < -36.8:                                         # cozinha (KX0..KX1, KY0..KY1): sem vigas no teto, a pedido do autor
        trechos = [(a, min(b, 14.3)) for a, b in trechos if a < 14.3] + [(max(a, 21.7), b) for a, b in trechos if b > 21.7]
    if abs(x + 7.5) < .3: trechos = [(a, b) for a, b in trechos if a > BY0 - .5]       # galeria da entrada: viga passava em cima da placa
    for y0, y1 in trechos:
        if y1 - y0 > .5: box("Pilotis_Viga", (.22, y1 - y0, .38), (x, (y0 + y1) / 2, Z1 - .35 - .19), M["pilotis"], C_GAL)
# --- fachada envelhecida: escorrimentos com textura (transparencia em degrade), sob os peitoris e sob a platibanda
def tex_escorrimento(S=256, H=512, seed=3):
    r = np.random.default_rng(seed); a = np.zeros((H, S)); yy = np.linspace(0, 1, H)[:, None]
    for _ in range(26):                                          # filetes verticais de largura e comprimento variados
        x0 = r.integers(0, S); w = r.integers(2, 14); L = r.uniform(.25, 1.0); f = r.uniform(.25, .8)
        xs = np.clip(np.arange(x0 - w, x0 + w), 0, S - 1)
        perfil = np.exp(-((np.arange(len(xs)) - w) / (w * .6)) ** 2)
        queda = np.clip(1 - yy / L, 0, 1) ** 1.6
        a[:, xs] = np.maximum(a[:, xs], f * queda * perfil[None, :])
    a = np.clip(a + .12 * np.clip(1 - yy / .15, 0, 1), 0, 1) * (.85 + .15 * r.random((H, S))) * .55
    rgba = np.zeros((H, S, 4), np.float32); rgba[..., 0], rgba[..., 1], rgba[..., 2] = .23, .21, .18; rgba[..., 3] = a
    img = bpy.data.images.new("escorrimento_fachada", S, H, alpha=True); img.pixels.foreach_set(np.flipud(rgba).ravel()); img.pack()
    return img
M["escorre"] = bpy.data.materials.new("Img_Mancha_Escorrimento")
_nt = M["escorre"].node_tree; _b = _nt.nodes.get("Principled BSDF"); _t = _nt.nodes.new("ShaderNodeTexImage"); _t.image = tex_escorrimento()
_nt.links.new(_t.outputs["Color"], _b.inputs["Base Color"]); _nt.links.new(_t.outputs["Alpha"], _b.inputs["Alpha"]); _b.inputs["Roughness"].default_value = .95
for attr, val in (("surface_render_method", "BLENDED"), ("blend_method", "BLEND")):
    try: setattr(M["escorre"], attr, val)
    except Exception: pass
for fy, vir, sgy in ((-.176, "-y", -1), (PROF + .176, "+y", 1)):
    for k in range(NM):
        for z0 in (Z1, Z2):
            if rnd.random() < .25:
                xc = X0 + MOD * (k + .5) + rnd.uniform(-.6, .6); w = rnd.uniform(1.2, 2.4); hh = rnd.uniform(.4, .8)
                zb = z0 + PISO / 2 - .05 - JH / 2
                quadro("Fachada_Escorrimento", (xc, fy, zb - hh / 2 + .05), vir, w, hh, M["escorre"], C_SOLTO)
        quadro("Platibanda_Escorrimento", (X0 + MOD * (k + .5) + rnd.uniform(-1, 1), fy - sgy * .05, Z3 + PL_H - .2 - .7), vir, rnd.uniform(2.5, 4.8), 1.4, M["escorre"], C_SOLTO)
# variacao de tom por placa pre-moldada (como na foto: cada placa um pouco diferente, manchas suaves de tempo e chuva).
# Decalque bem transparente por modulo, vazado no lugar da janela para nao sujar as venezianas.
def tex_tom_placa(seed, W=320, H=214, janela=True):
    r = np.random.default_rng(seed); yy, xx = np.mgrid[0:H, 0:W]; u = xx / W * MOD; v = (1 - yy / H) * PISO
    al = np.zeros((H, W))
    for _ in range(7):                                           # manchas grandes e suaves
        cx, cy, sx, sy = r.uniform(0, MOD), r.uniform(0, PISO), r.uniform(.6, 2.2), r.uniform(.4, 1.6)
        al += r.uniform(.03, .07) * np.exp(-(((u - cx) / sx) ** 2 + ((v - cy) / sy) ** 2))
    al += .05 * np.clip(1 - v / .6, 0, 1) ** 2                   # um pouco mais sujo junto a base de cada placa
    for _ in range(4):                                           # filetes verticais finos de chuva
        x0 = r.uniform(.2, MOD - .2); w = r.uniform(.03, .1); L = r.uniform(.4, 1.6)
        al += r.uniform(.02, .05) * np.exp(-((u - x0) / w) ** 2) * np.clip(1 - (PISO - v) / L, 0, 1)
    al *= .85 + .3 * r.random((H, W))
    if janela:                                                   # janela arredondada (mesma do painel_simples)
        dx = np.abs(u - MOD / 2) - (JW / 2 - JR); dy = np.abs(v - (PISO / 2 - .05)) - (JH / 2 - JR)
        d = np.hypot(np.maximum(dx, 0), np.maximum(dy, 0)) + np.minimum(np.maximum(dx, dy), 0) - JR
        al *= np.clip((d - .02) / .05, 0, 1)
    borda = np.minimum(np.minimum(u, MOD - u) / .5, np.minimum(v, PISO - v) / .4)        # some suave nas bordas (sem linha entre placas)
    al *= np.clip(borda, 0, 1) ** 1.5
    rgba = np.zeros((H, W, 4), np.float32); rgba[..., 0], rgba[..., 1], rgba[..., 2] = .34, .32, .28; rgba[..., 3] = np.clip(al, 0, .22)
    return rgba
def _mat_alpha(nome, rgba):
    m = bpy.data.materials.new("Img_" + nome); nt = m.node_tree; b = nt.nodes.get("Principled BSDF"); t = nt.nodes.new("ShaderNodeTexImage")
    h, w = rgba.shape[:2]; img = bpy.data.images.new(nome, w, h, alpha=True); img.pixels.foreach_set(np.flipud(rgba).ravel()); img.pack(); t.image = img
    nt.links.new(t.outputs["Color"], b.inputs["Base Color"]); nt.links.new(t.outputs["Alpha"], b.inputs["Alpha"]); b.inputs["Roughness"].default_value = .95
    for attr, val in (("surface_render_method", "BLENDED"), ("blend_method", "BLEND")):
        try: setattr(m, attr, val)
        except Exception: pass
    return m
TOM_PLACA = [_mat_alpha("tom_placa_alpha_%d" % k, tex_tom_placa(20 + k)) for k in range(4)]
TOM_PLATIB = [_mat_alpha("tom_platibanda_alpha_%d" % k, tex_tom_placa(40 + k, janela=False)) for k in range(2)]
for fy, vir in (((-.182, "-y"), (PROF + .182, "+y")) if not FACHADA_GASTA else ()):   # na fachada gasta a textura ja tem as manchas
    for k in range(NM):
        xc = X0 + MOD * (k + .5)
        for z0 in (Z1, Z2):
            quadro("Fachada_Tom_Placa", (xc, fy, z0 + PISO / 2), vir, MOD, PISO, rnd.choice(TOM_PLACA), C_SOLTO)
        quadro("Platibanda_Tom_Placa", (xc, -.206 if vir == "-y" else PROF + .206, Z3 + PL_H / 2 - .2), vir, MOD, PL_H, rnd.choice(TOM_PLATIB), C_SOLTO)
# --- salas como a foto atual do Tancredo: ventilador de parede, eletrodutos aparentes, forro modular, estante branca
def ventilador_parede(nome, x, y, z, rz):
    # so a chapa de fixacao na parede (+x); motor, grade e helice girando sao montados no site (crise/vida.js).
    # Antes o ventilador inteiro saia virado para DENTRO da parede (a grade aparecia na sala vizinha).
    box(nome + "_Suporte", (.03, .12, .16), (x + .105, y, z), M["preto"], C_SOLTO)
def eletrodutos(nome, x0, x1, y, z, n=2):
    for k in range(n): cyl(nome, .02, .02, x1 - x0, ((x0 + x1) / 2, y, z - k * .06), M["pvc"], C_SOLTO, rot=(0, PI / 2, 0), seg=8)
def forro_modular(nome, x0, x1, y0, y1, z, passo=.625):
    for k in range(int((x1 - x0) / passo) + 1): box(nome, (.02, y1 - y0, .01), (x0 + k * passo, (y0 + y1) / 2, z - .006), M["junta"], C_SOLTO)
    for k in range(int((y1 - y0) / passo) + 1): box(nome, (x1 - x0, .02, .01), ((x0 + x1) / 2, y0 + k * passo, z - .006), M["junta"], C_SOLTO)
def estante(nome, x, y, rz, larg=3.6, zf=FZ):
    """Estante baixa de aco branca sob a janela (fundo contra a parede, frente para a sala), com material escolar."""
    r = vazio(nome, (x, y, zf), C_MOV, rz); cores = ("papel_am", "lix_azul", "lix_verm", "papel", "lix_verde")
    box(nome + "_Fundo", (larg, .02, 1.0), (0, -.18, .5), M["branco"], C_MOV, r)
    for z in (.06, .5, .98): box(nome + "_Prateleira", (larg, .38, .025), (0, 0, z), M["branco"], C_MOV, r)
    for xs in (-larg / 2, -larg / 6, larg / 6, larg / 2): box(nome + "_Lateral", (.025, .38, 1.0), (xs, 0, .5), M["branco"], C_MOV, r)
    box(nome + "_Rodape", (larg, .02, .06), (0, .18, .03), M["metal"], C_MOV, r)
    for k in range(16):                                         # caixas, ficharios e pilhas de livros nas duas prateleiras de baixo e em cima
        z = (.075, .515, .995)[k % 3]; h = rnd.uniform(.1, .32) if k % 3 < 2 else rnd.uniform(.05, .2)
        box(nome + "_Material", (rnd.uniform(.12, .32), rnd.uniform(.2, .3), h), (rnd.uniform(-larg / 2 + .2, larg / 2 - .2), rnd.uniform(-.04, .04), z + h / 2), M[cores[k % 5]], C_SOLTO, r)
def detalhes_sala(nome, x0, x1, y0, y1, zf, qx, porta_y):
    """Detalhes da foto: quadro verde pequeno ao lado do branco, ventiladores de parede, eletrodutos, forro modular, estante."""
    yc = (y0 + y1) / 2
    qy = QUADRO_Y.get(nome, yc); lado = -1 if qy + 3.15 > y1 - .05 else 1          # ao lado do branco (do outro lado se nao couber)
    box(nome + "_Quadro_Verde", (.04, 1.2, 1.0), (qx, qy + lado * 2.55, zf + 1.5), M["verde_quadro"], C_SOLTO)
    for y in (y0 + .9, y1 - .9): ventilador_parede(nome + "_Ventilador_Parede", x1 - .12, y, zf + 2.55, PI / 2)
    eletrodutos(nome + "_Eletroduto", x0 + .2, x1 - .2, y0 + .12 if porta_y > yc else y1 - .12, zf + PD - .15)
    forro_modular(nome + "_Forro_Grade", x0 + .1, x1 - .1, y0 + .1, y1 - .1, zf + PD - .03)
    estante(nome + "_Estante", x1 - 2.2, y0 + .3 if porta_y > yc else y1 - .3, 0 if porta_y > yc else PI, zf=zf)
detalhes_sala("Sala_104", 2.0, 12.0, YC1, BY1, FZ, 2.0 + .15, YC1)
for nome, x0, x1, y0, y1, py in (("Sala_201", 10.0, 20.0, .5, PC0, PC0), ("Sala_202", 20.0, 30.0, .5, PC0, PC0), ("Sala_203", 30.0, 40.0, .5, PC0, PC0), ("Sala_204", 10.0, 20.0, PC1, PROF - .5, PC1)):
    detalhes_sala(nome, x0, x1, y0, y1, P1Z, x0 + .14, py)
# --- vida na sala de aula: materia no quadro, relogio, cadernos e estojos nas carteiras, mochilas no chao
M.update({"cad_%d" % i: mat("Caderno_Capa_%d" % i, c, .7) for i, c in enumerate(("#c0392b", "#1f6fb2", "#e2a91b", "#2e8b57", "#7a3fa0", "#e86a92"))})
M.update({"moc_%d" % i: mat("Mochila_Sala_%d" % i, c, .85) for i, c in enumerate(("#2b3a55", "#8c1d24", "#1d1d20", "#2f6b8f", "#5b2a6e", "#3d4a2a"))})
M["lapis"] = mat("Lapis_Amarelo", "#f2c230", .5)
MATERIAS = (("PORTUGUÊS", "Interpretação de texto", "1) Leia o texto da pág. 42", "2) Responda no caderno"),
            ("MATEMÁTICA", "Frações equivalentes", "1/2 = 2/4 = 4/8", "Exercícios pág. 58"),
            ("CIÊNCIAS", "O ciclo da água", "evaporação · condensação", "precipitação"),
            ("HISTÓRIA", "Brasil Colônia", "Trabalho: entregar sexta", "Ler cap. 3"))
QUADRO_ESCRITO = ("Sala_202", "Sala_204")          # quadro do autor ja escrito (matematica, fracoes): sem o texto do codigo
def vida_sala(nome, x0, x1, y0, y1, idx, frente_y):
    qx = x0 + .14; yc = QUADRO_Y.get(nome, (y0 + y1) / 2); zq = P1Z + 1.5
    t1, t2, t3, t4 = MATERIAS[idx % len(MATERIAS)]
    if nome in QUADRO_ESCRITO and os.path.exists(os.path.join(AQUI, "modelos", "quadro_branco_variacao_realista.glb")): t1 = None
    for _t, _a, _pos, _m in (() if not t1 else (("Rio, 10 de novembro", .09, (qx + .025, yc - 1.0, zq + .46), "texto_az"), (t1, .17, (qx + .025, yc + .1, zq + .26), "texto_az"),
                             (t2, .12, (qx + .025, yc + .1, zq + .04), "texto_pr"), (t3, .11, (qx + .025, yc + .1, zq - .17), "texto_pr"), (t4, .11, (qx + .025, yc + .1, zq - .37), "texto_pr"))):
        texto(nome + "_Quadro_Texto", _t, _a, _pos, "+x", M[_m], C_SOLTO)
    relogio(nome + "_Relogio", x0 + .1, yc - 2.7, P1Z + 2.45, PI / 2)     # na parede do quadro, virado para a sala
    ys = [y0 + 1.6 + k * 1.25 for k in range(int((y1 - y0 - 2.4) / 1.25) + 1)]
    ys = ys[:-1] if abs(frente_y - y1) < abs(frente_y - y0) else ys[1:]      # mesma fileira livre junto a porta de sala_aula
    for x in [x0 + 2.8 + k * 1.5 for k in range(5)]:
        for y in ys:
            if rnd.random() < .6:                                   # caderno aberto ou fechado sobre o tampo
                ang = rnd.uniform(-.35, .35)
                box(nome + "_Caderno", (.2, .28, .012), (x + rnd.uniform(-.05, .08), y + rnd.uniform(-.12, .12), P1Z + .728), M["cad_%d" % rnd.randrange(6)], C_SOLTO, rot=(0, 0, ang))
                if rnd.random() < .5:
                    cyl(nome + "_Lapis", .004, .004, .17, (x + .1, y + rnd.uniform(-.1, .1), P1Z + .737), M["lapis"], C_SOLTO, rot=(PI / 2, 0, rnd.uniform(0, PI)), seg=6)
            if rnd.random() < .45:                                  # mochila no chao, ao lado da cadeira
                box(nome + "_Mochila_Chao", (.3, .17, .38), (x + .48 + rnd.uniform(-.05, .05), y + .34, P1Z + .19), M["moc_%d" % rnd.randrange(6)], C_SOLTO, rot=(rnd.uniform(-.2, .2), 0, rnd.uniform(-.4, .4)), bevel=.05)
for k, (nome, x0, x1, y0, y1, fy) in enumerate((("Sala_201", 10.0, 20.0, .5, PC0, PC0 - .4), ("Sala_202", 20.0, 30.0, .5, PC0, PC0 - .4), ("Sala_203", 30.0, 40.0, .5, PC0, PC0 - .4), ("Sala_204", 10.0, 20.0, PC1, PROF - .5, PC1 + .4))):
    vida_sala(nome, x0, x1, y0, y1, k, fy)
# --- ginasio coberto (o segundo volume dos CIEPs): cobertura em arco sobre pilares e quadra poliesportiva escolar
# Padrao das quadras de escola publica (memoriais FNDE / prefeituras): piso de concreto com pintura acrilica ou epoxi,
# area de jogo verde e faixa externa vermelho-oxido; linhas de 5 cm por modalidade (futsal branco, basquete amarelo,
# volei azul); arquibancada em placas de concreto sobre estrutura de concreto. Medidas da quadra (14 x 22 m) ESTIMADAS.
M.update({"quadra": mat("Piso_Quadra", "#2f6a4b", .55), "quadra_borda": mat("Piso_Quadra_Borda", "#93453a", .55),
          "linha_br": mat("Linha_Quadra_Branca", "#e9e9e4", .5), "linha_am": mat("Linha_Quadra_Amarela", "#e3b52c", .5),
          "linha_az": mat("Linha_Quadra_Azul", "#2d5fa8", .5), "tabela": mat("Tabela_Basquete", "#f1f1ee", .4),
          "aro": mat("Aro_Basquete", "#d2541f", .4, .5), "rede": mat("Rede_Trave", "#f2f2f2", .8, alpha=.35)})
GX0, GX1, GY0, GY1 = 33.0, 55.0, -36.5, -11.0
QX, QY, QW, QL = 42.25, -23.75, 14.0, 22.0                     # centro, largura (x) e comprimento (y) da area de jogo
ZQ = FZ + .085                                                  # topo do piso da quadra
box("Ginasio_Piso", (GX1 - GX0, GY1 - GY0, .12), ((GX0 + GX1) / 2, (GY0 + GY1) / 2, FZ + .02), M["piso_pilotis"], C_PAT)
box("Ginasio_Piso_Borda", (17.5, 24.9, .004), (QX, QY, ZQ + .002), M["quadra_borda"], C_PAT)
box("Ginasio_Piso_Jogo", (QW, QL, .004), (QX, QY, ZQ + .004), M["quadra"], C_PAT)
def faixa(nome, pts, m, w=.05, z=ZQ + .007, fechado=False):
    """Linha pintada no piso: fita de largura w ao longo de uma polilinha."""
    if fechado: pts = list(pts) + [pts[0]]
    vs, fs = [], []
    for i, (x, y) in enumerate(pts):
        a = pts[max(i - 1, 0)]; b = pts[min(i + 1, len(pts) - 1)]
        dx, dy = b[0] - a[0], b[1] - a[1]; L = math.hypot(dx, dy) or 1; nx, ny = -dy / L * w / 2, dx / L * w / 2
        vs += [(x + nx, y + ny, z), (x - nx, y - ny, z)]
        if i: fs.append((2 * i - 2, 2 * i - 1, 2 * i + 1, 2 * i))
    malha(nome, vs, fs, m, C_SOLTO)
def arco_pts(cx, cy, r, a0, a1, n=24): return [(cx + r * math.cos(a0 + (a1 - a0) * k / n), cy + r * math.sin(a0 + (a1 - a0) * k / n)) for k in range(n + 1)]
qx0, qx1, qy0, qy1 = QX - QW / 2, QX + QW / 2, QY - QL / 2, QY + QL / 2
# futsal (branco): limites, linha central, circulo central, areas de meta e marcas de penalti
faixa("Ginasio_Linha_Futsal", [(qx0, qy0), (qx1, qy0), (qx1, qy1), (qx0, qy1)], M["linha_br"], fechado=True)
faixa("Ginasio_Linha_Futsal", [(qx0, QY), (qx1, QY)], M["linha_br"])
faixa("Ginasio_Linha_Futsal", arco_pts(QX, QY, 2.5, 0, 2 * PI, 40), M["linha_br"])
for s, yl in ((1, qy0), (-1, qy1)):
    a_esq = (PI / 2, PI) if s > 0 else (PI, 1.5 * PI)
    a_dir = (0, PI / 2) if s > 0 else (1.5 * PI, 2 * PI)
    faixa("Ginasio_Linha_Futsal", arco_pts(QX - 1.5, yl, 4.0, *a_esq), M["linha_br"])
    faixa("Ginasio_Linha_Futsal", arco_pts(QX + 1.5, yl, 4.0, *a_dir), M["linha_br"])
    faixa("Ginasio_Linha_Futsal", [(QX - 1.5, yl + s * 4.0), (QX + 1.5, yl + s * 4.0)], M["linha_br"])
    torno("Ginasio_Marca_Penalti", [(0, ZQ + .007), (.1, ZQ + .007)], M["linha_br"], C_SOLTO, pos=(QX, yl + s * 5.0, 0), seg=12)
# basquete (amarelo): garrafao, lance livre e linha de 3 pontos (reduzida, quadra escolar)
for s, yl in ((1, qy0), (-1, qy1)):
    faixa("Ginasio_Linha_Basquete", [(QX - 1.8, yl), (QX - 1.8, yl + s * 4.6), (QX + 1.8, yl + s * 4.6), (QX + 1.8, yl)], M["linha_am"])
    faixa("Ginasio_Linha_Basquete", arco_pts(QX, yl + s * 4.6, 1.8, 0, PI) if s > 0 else arco_pts(QX, yl + s * 4.6, 1.8, PI, 2 * PI), M["linha_am"])
    tres = arco_pts(QX, yl + s * 1.2, 6.0, PI, 0, 30) if s > 0 else arco_pts(QX, yl + s * 1.2, 6.0, PI, 2 * PI, 30)
    faixa("Ginasio_Linha_Basquete", [(QX - 6.0, yl)] + tres + [(QX + 6.0, yl)], M["linha_am"])
faixa("Ginasio_Linha_Basquete", arco_pts(QX, QY, 1.8, 0, 2 * PI, 32), M["linha_am"])
# volei (azul): 9 x 18 centrada, linhas de ataque a 3 m da rede
vx0, vx1, vy0, vy1 = QX - 4.5, QX + 4.5, QY - 9.0, QY + 9.0
faixa("Ginasio_Linha_Volei", [(vx0, vy0), (vx1, vy0), (vx1, vy1), (vx0, vy1)], M["linha_az"], z=ZQ + .006, fechado=True)
for dy in (-3.0, 3.0): faixa("Ginasio_Linha_Volei", [(vx0, QY + dy), (vx1, QY + dy)], M["linha_az"], z=ZQ + .006)
for sx in (-1, 1):                                              # postes de volei (sem rede, encaixados no piso)
    cyl("Ginasio_Poste_Volei", .045, .045, 2.55, (QX + sx * 5.2, QY, ZQ + 1.275), M["metal"], C_SOLTO, seg=10)
# traves de futsal com rede e tabelas de basquete atras do fundo
for s, yl in ((1, qy0), (-1, qy1)):
    for dx in (-1.5, 1.5):
        box("Ginasio_Trave", (.08, .08, 2.0), (QX + dx, yl, ZQ + 1.0), M["branco"], C_SOLTO)
        barra("Ginasio_Trave_Fundo", (QX + dx, yl, ZQ + 2.0), (QX + dx, yl - s * .9, ZQ), .015, M["metal"], C_SOLTO, seg=6)
    box("Ginasio_Trave_Travessao", (3.08, .08, .08), (QX, yl, ZQ + 2.0), M["branco"], C_SOLTO)
    malha("Ginasio_Rede", [(QX - 1.5, yl, ZQ + 2.0), (QX + 1.5, yl, ZQ + 2.0), (QX + 1.5, yl - s * .9, ZQ), (QX - 1.5, yl - s * .9, ZQ)], [(0, 1, 2, 3)], M["rede"], C_SOLTO)
    yp = yl - s * 1.25                                          # poste da tabela, fora da area de jogo
    box("Ginasio_Basquete_Poste", (.18, .18, 3.5), (QX, yp, ZQ + 1.75), M["grafite"], C_SOLTO)
    box("Ginasio_Basquete_Braco", (.12, 1.1, .12), (QX, yp + s * .55, ZQ + 3.3), M["grafite"], C_SOLTO)
    box("Ginasio_Basquete_Tabela", (1.8, .04, 1.05), (QX, yp + s * 1.1, ZQ + 3.38), M["tabela"], C_SOLTO)
    for zq in (3.15, 3.63): box("Ginasio_Basquete_Quadro", (.59, .045, .03), (QX, yp + s * 1.1, ZQ + zq), M["preto"], C_SOLTO)
    for dx in (-.28, .28): box("Ginasio_Basquete_Quadro", (.03, .045, .48), (QX + dx, yp + s * 1.1, ZQ + 3.39), M["preto"], C_SOLTO)
    torno("Ginasio_Basquete_Aro", [(.225, 3.05), (.245, 3.05), (.245, 3.07), (.225, 3.07), (.225, 3.05)], M["aro"], C_SOLTO, pos=(QX, yp + s * 1.1 + s * .26, ZQ), seg=20)
# arquibancada de concreto (4 degraus de 0,45 x 0,80) ao longo do lado leste, com escada lateral e guarda-corpo
def degraus(nome, x0, y0, y1, n, passo, alt, m, col):
    """Bloco de degraus numa peca so: perfil em escada (x, z) extrudado de y0 a y1. Antes eram caixas sobrepostas, uma
    dentro da outra, e a textura emendava/piscava nas laterais."""
    perfil = [(x0, FZ)]
    for k in range(n):
        perfil += [(x0 + passo * k, FZ + alt * (k + 1)), (x0 + passo * (k + 1), FZ + alt * (k + 1))]
    perfil.append((x0 + passo * n, FZ))
    P = len(perfil)
    v = [(x, y0, z) for x, z in perfil] + [(x, y1, z) for x, z in perfil]
    f = [tuple(range(P)), tuple(range(2 * P - 1, P - 1, -1))] + [(i, (i + 1) % P, P + (i + 1) % P, P + i) for i in range(P)]
    malha(nome, v, f, m, col)
degraus("Ginasio_Arquibancada", 51.7, QY - 9.0, QY + 9.0, 4, .8, .45, M["concreto"], C_PAT)
degraus("Ginasio_Arquibancada_Escada", 51.7, QY + 9.0, QY + 10.0, 8, .4, .225, M["concreto"], C_PAT)
barra("Ginasio_Arquibancada_Guarda_Corpo", (54.9, QY - 9.0, FZ + 2.9), (54.9, QY + 10.0, FZ + 2.9), .025, M["grafite"], C_SOLTO, seg=8)
for k in range(8): barra("Ginasio_Arquibancada_Montante", (54.9, QY - 9.0 + k * 2.7, FZ + 1.8), (54.9, QY - 9.0 + k * 2.7, FZ + 2.9), .02, M["grafite"], C_SOLTO, seg=6)
bloqueio("Bloqueio_Arquibancada", (3.3, 19.0, 1.8), (53.35, QY + .5, FZ + .9))
H_G = 6.5                                                        # altura dos pilares (ESTIMADA)
for k in range(6):
    y = GY0 + k * (GY1 - GY0) / 5
    for x in (GX0, GX1): box("Ginasio_Pilar", (.5, .5, H_G), (x, y, FZ + H_G / 2), M["branco_fach"], C_PAT)
    box("Ginasio_Viga", (GX1 - GX0, .4, .5), ((GX0 + GX1) / 2, y, FZ + H_G - .25), M["branco_fach"], C_PAT)
n_arco = 14                                                      # cobertura em arco (telha metalica), em faixas
for i in range(n_arco):
    a0, a1 = PI * i / n_arco, PI * (i + 1) / n_arco; R = (GX1 - GX0) / 2
    xa, za = (GX0 + GX1) / 2 - R * math.cos(a0), H_G + 2.2 * math.sin(a0); xb, zb = (GX0 + GX1) / 2 - R * math.cos(a1), H_G + 2.2 * math.sin(a1)
    corda = math.hypot(xb - xa, zb - za)                         # placa com espessura (plano simples saia preto no lightmap)
    box("Ginasio_Cobertura", (corda + .02, GY1 - GY0 + 1.2, .06), ((xa + xb) / 2, (GY0 + GY1) / 2, FZ + (za + zb) / 2), M["telha"], C_PAT, rot=(0, -math.atan2(zb - za, xb - xa), 0))
box("Ginasio_Mureta", (.2, GY1 - GY0, 1.0), (GX0, (GY0 + GY1) / 2, FZ + .5), M["branco_fach"], C_PAT)
# --- biblioteca (terceiro volume): predio OCTOGONAL de um pavimento (o decreto de tombamento cita "as bibliotecas octogonais"), faixa de janelas e beiral
BXc, BYc, BR = -44.0, -27.0, 6.5
torno("Biblioteca_Parede", [(BR, FZ), (BR, FZ + 1.0)], M["branco_fach"], C_PAT, pos=(BXc, BYc, 0), seg=8)
torno("Biblioteca_Janelas", [(BR - .05, FZ + 1.0), (BR - .05, FZ + 2.6)], M["vidro"], C_SOLTO, pos=(BXc, BYc, 0), seg=8)
torno("Biblioteca_Parede_Alta", [(BR, FZ + 2.6), (BR, FZ + 3.6)], M["branco_fach"], C_PAT, pos=(BXc, BYc, 0), seg=8)
for k in range(8):
    a = 2 * PI * k / 8; box("Biblioteca_Montante", (.12, .25, 1.6), (BXc + BR * math.cos(a), BYc + BR * math.sin(a), FZ + 1.8), M["branco_fach"], C_SOLTO, rot=(0, 0, a))
torno("Biblioteca_Laje", [(0, FZ + 3.6), (BR + 1.2, FZ + 3.6), (BR + 1.2, FZ + 3.9), (0, FZ + 3.9)], M["branco_fach"], C_PAT, pos=(BXc, BYc, 0), seg=8)
torno("Biblioteca_Interior", [(BR - .4, FZ + .1), (BR - .4, FZ + 3.5)], M["escuro"], C_PAT, pos=(BXc, BYc, 0), seg=8)
box("Biblioteca_Porta", (.06, 1.8, 2.2), (BXc + BR * math.cos(PI / 8) + .03, BYc, FZ + 1.1), M["porta_ferro"], C_PAT)
texto("Biblioteca_Placa", "BIBLIOTECA", .22, (BXc + BR * math.cos(PI / 8) + .08, BYc, FZ + 3.1), "+x", M["texto_az"], C_SOLTO)
bloqueio("Bloqueio_Biblioteca", (BR * 1.6, BR * 1.6, 3.6), (BXc, BYc, FZ + 1.8))

# ------------------------------------------------------------------ 7. viatura
r = carro_modelo("Viatura_PM", C_VEIC, "perua", (10.0, -42.6, 0), PI, cor="#eceded", escala=1.08)
if r:
    VTR, sy_, inf = r
    giroflex(VTR, C_VEIC, -.25, inf["alt"] + .03, larg=1.05)
    faixa_lateral("Viatura_Listra_Azul", VTR, C_VEIC, sy_, -2.0, 1.68, .54, .71, M["faixa_pm"])
    for lado in (1, -1):
        v = "+y" if lado > 0 else "-y"
        texto("Adesivo_Policia_Militar", "POLÍCIA MILITAR", .085, (-.15, sy_(-.15, .89, lado) + lado * .008, .89), v, M["texto_az"], C_VEIC, VTR)
        texto("Adesivo_190", "190", .12, (-1.67, sy_(-1.67, .91, lado) + lado * .008, .91), v, M["texto_az"], C_VEIC, VTR)
        cyl("Brasao_Imagem", .09, .09, .004, (1.03, sy_(1.03, .89, lado) + lado * .006, .89), M["brasao"], C_VEIC, VTR, rot=(PI / 2, 0, 0), seg=28)
else:
    say("aviso: modelos/carros/perua.glb nao encontrado; cena sem viatura")

# ------------------------------------------------------------------ 8. luzes
sol = luz("Sol", "SUN", 4.5, "#fff2dc", (0, 0, 40), C_LUZ, angle=math.radians(2.0))   # sol forte de manha (antes 3,6)
sol.rotation_euler = (math.radians(48), 0, math.radians(-35))
def tubo(nome, x, y, watts, comp=1.2, col=C_TER, desce=0.0, ao_longo_x=True):
    luminaria(nome, x, y, FZ + PD - desce, col, comp=comp + .05, ao_longo_x=ao_longo_x)
    if desce >= .1:                                                    # luminaria pendurada abaixo das vigas (pilotis)
        for dx in (-comp / 3, comp / 3): barra(nome + "_Pendente", (x + dx, y, FZ + PD), (x + dx, y, FZ + PD - desce + .02), .006, M["metal"], C_SOLTO, seg=4)
    luz(nome + "_Luz", "POINT", watts, "#eaf2ff", (x, y, FZ + PD - .4 - desce), C_LUZ, shadow_soft_size=.3)
for x, y in ((-7.5, 5.0), (-4.5, 5.0), (-7.5, 8.2), (-4.5, 8.2)): tubo("Luz_Recepcao", x, y, 45)
for x, y in ((0.5, 5.0), (3.8, 5.0), (0.5, 8.2), (3.8, 8.2)): tubo("Luz_Direcao", x, y, 40)
for x in range(-17, 20, 5): tubo("Luz_Corredor", x, 11.5, 35)
for x, y in ((-17.5, 15.0), (-14.5, 17.0)): tubo("Luz_Banheiro", x, y, 30)
for x, y in ((4.5, 14.8), (9.5, 14.8), (4.5, 17.6), (9.5, 17.6)): tubo("Luz_Sala_104", x, y, 40)
# pilotis e rampa: calhas fluorescentes no teto (como nas fotos de CIEP), em grade nas duas alas abertas e nas faixas da frente e dos fundos
for x in range(-45, 50, 10):
    # no vao entre duas vigas (as vigas ficam a cada 1,25 m a partir de x = -50), paralela a elas e rente a laje
    for y in (1.5, PROF - 1.5): tubo("Luz_Pilotis_Borda", x + .625, y, 45, col=C_GAL, desce=.02, ao_longo_x=False)
for sx in (-1, 1):
    for k in range(6):
        for y in (6.0, 16.0):
            if 23.0 < sx * (22.5 + 5 * k) < 37.5 and y > 12: continue        # area da rampa
            tubo("Luz_Pilotis", sx * (22.5 + 5 * k) + .625, y, 60, col=C_GAL, desce=.02, ao_longo_x=False)

# ------------------------------------------------------------------ 9. pontos do treinamento (cena.json)
ponto("Inicio", PX + 3.0, -41.5, (-.2, 1)); ponto("Parceiro", PX + 4.5, -41.0, (-.4, 1)); ponto("Inspetora", PX + 4.1, -35.6, (-.3, -1))
ponto("Responsavel", -6.0, 5.0, (0, -1)); ponto("Diretora", 2.4, 7.8, (0, -1))
ponto("Aluno_Sala", 6.65, 15.9, (-1, 0)); ponto("Aluno_Banheiro", -13.6, 16.2, (1, 0)); ponto("Aluno_Corredor", -14.5, 11.6, (1, 0))
ponto("Ferido", -11.0, 10.45, (1, 0)); ponto("Ponto_Encontro", 14.0, -20.0, (0, 1))

# ------------------------------------------------------------------ 10. cameras, ceu, render
camera("Camera_Rua", (PX + 3.0, -41.5, FZ + 1.6), (PX, -20.0, FZ + 3.0), 18)
camera("Camera_Patio", (-6.0, -26.0, FZ + 1.6), (2.0, 4.0, FZ + 5.0), 16)
camera("Camera_Passarela", (PX, -34.0, FZ + 1.6), (PX, -5.0, FZ + 1.8), 16)
camera("Camera_Recepcao", (-7.5, 1.5, FZ + 1.6), (-5.0, 8.0, FZ + 1.2), 15)
camera("Camera_Direcao", (-1.2, 4.0, FZ + 1.6), (3.5, 8.5, FZ + 1.0), 14)
camera("Camera_Corredor", (-6.8, 11.5, FZ + 1.6), (-19.0, 11.5, FZ + 1.3), 15)
camera("Camera_Sala_104", (6.95, 13.6, FZ + 1.6), (8.0, 18.5, FZ + 1.0), 14)
camera("Camera_Pilotis", (22.5, -4.0, FZ + 1.6), (30.0, 12.0, FZ + 1.5), 16)
camera("Camera_Rampa", (22.0, 14.0, FZ + 1.6), (34.0, 14.0, FZ + 2.6), 16)
camera("Camera_Pav1", (11.5, 11.0, Z1 + 1.6), (38.0, 11.0, Z1 + 1.2), 15)
camera("Camera_Sala_201", (19.4, 8.8, Z1 + 1.6), (10.5, 3.0, Z1 + 1.0), 14)
p = camera("Camera_Planta", (0, -8, 90.0), (0, -8, 0)); p.data.type = "ORTHO"; p.data.ortho_scale = 70
p.rotation_euler = (0, 0, 0)
scene.camera = bpy.data.objects["Camera_Patio"]
world = bpy.data.worlds.get("World") or bpy.data.worlds.new("World"); scene.world = world
bg = world.node_tree.nodes.get("Background")
if bg:
    bg.inputs["Color"].default_value = (*lin(hx("#9fbcd8")), 1); bg.inputs["Strength"].default_value = 1.0
# ILUMINACAO DO CEU: True = o bake usa o mesmo HDRI do ceu visivel no site (luz de ceu real, sombras com tom do ceu).
# False volta exatamente ao ceu de cor unica da versao "antes-da-iluminacao".
BAKE_COM_HDRI = True
HDRI_CEU = os.path.normpath(os.path.join(AQUI, "..", "04_ThreeJS", "hdri", "kloofendal_48d_partly_cloudy_puresky_2k.hdr"))
if bg and BAKE_COM_HDRI and os.path.exists(HDRI_CEU):
    nt = world.node_tree
    tc = nt.nodes.new("ShaderNodeTexCoord"); mp = nt.nodes.new("ShaderNodeMapping"); env = nt.nodes.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(HDRI_CEU, check_existing=True)
    mp.inputs["Rotation"].default_value = (0, 0, math.radians(17))      # sol do HDRI na mesma direcao do Sol da cena
    lim = nt.nodes.new("ShaderNodeVectorMath"); lim.operation = "MINIMUM"; lim.inputs[1].default_value = (3.0, 3.0, 3.0)   # tira o disco do sol (o Sol da cena ja faz a sombra)
    nt.links.new(tc.outputs["Generated"], mp.inputs["Vector"]); nt.links.new(mp.outputs["Vector"], env.inputs["Vector"])
    nt.links.new(env.outputs["Color"], lim.inputs[0]); nt.links.new(lim.outputs["Vector"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 0.55                      # luz de ceu mais baixa: sombras mais marcadas (antes 0,8)
scene.unit_settings.system = "METRIC"
scene.render.resolution_x, scene.render.resolution_y = 1920, 1080
scene.render.engine = "CYCLES"; scene.cycles.samples = 128; scene.cycles.use_denoising = True
for attr, val in (("view_transform", "AgX"), ("look", "AgX - Medium High Contrast")):
    try: setattr(scene.view_settings, attr, val)
    except Exception: pass
MEDIDAS_ESTIMADAS = {
    "comprimento_bloco_m": X1 - X0, "profundidade_bloco_m": PROF, "modulo_m": MOD, "pavimentos": 3, "altura_entre_pavimentos_m": PISO,
    "janela_m": [JW, JH, JR], "arco_terreo_m": [AW, AH, AR], "platibanda_m": PL_H, "corredor_central_m": YC1 - YC0,
    "recepcao_m": [8, 7], "direcao_m": [8, 7], "sala_104_m": [10, 6], "banheiro_m": [8, 6], "passarela_largura_m": PW, "muro_altura_m": MURO_H,
}
scene["medidas_estimadas"] = str(MEDIDAS_ESTIMADAS)
# ------------------------------------------------------------------ alambrado da quadra (pontas, atras das tabelas)
# Tela de arame galvanizado em losango, 4 m de altura, postes de tubo galvanizado a cada 2,5 m e travessa no topo,
# como nas quadras escolares. Paineis por vao (a tela repete na escala certa).
def _tela_cinza():
    yy, xx = np.mgrid[0:512, 0:256]; u = xx / 256 * 14; v = yy / 512 * 28
    d1 = np.abs(((u + v) % 1) - .5); d2 = np.abs(((u - v) % 1) - .5)
    rgba = np.zeros((512, 256, 4), np.float32); rgba[..., 0], rgba[..., 1], rgba[..., 2] = .62, .64, .66
    rgba[..., 3] = ((d1 > .42) | (d2 > .42)).astype(np.float32)
    return rgba
M["tela_alambrado"] = bpy.data.materials.new("Img_Tela_Alambrado_alpha")
_nt = M["tela_alambrado"].node_tree; _b = _nt.nodes.get("Principled BSDF"); _t = _nt.nodes.new("ShaderNodeTexImage")
_im = bpy.data.images.new("tela_alambrado_alpha", 256, 512, alpha=True); _im.pixels.foreach_set(np.flipud(_tela_cinza()).ravel()); _im.pack(); _t.image = _im
_nt.links.new(_t.outputs["Color"], _b.inputs["Base Color"]); _nt.links.new(_t.outputs["Alpha"], _b.inputs["Alpha"]); _b.inputs["Metallic"].default_value = .6
for attr, val in (("surface_render_method", "BLENDED"), ("blend_method", "BLEND")):
    try: setattr(M["tela_alambrado"], attr, val)
    except Exception: pass
M["galvanizado_tubo"] = mat("Tubo_Galvanizado", "#9da2a6", .4, .8)
H_AL, VAO = 4.0, 2.5
for ya in (GY0 + .35, GY1 - .35):
    xs = [GX0 + .3 + k * VAO for k in range(int((51.5 - GX0 - .3) / VAO) + 1)]
    for k, x in enumerate(xs):
        cyl("Alambrado_Poste", .03, .03, H_AL, (x, ya, FZ + H_AL / 2), M["galvanizado_tubo"], C_SOLTO, seg=8)
        if k + 1 < len(xs):
            x2 = xs[k + 1]
            adesivo("Alambrado_Tela", lambda u, v, x=x, x2=x2, ya=ya: Vector((x + (x2 - x) * u, ya, FZ + .1 + v * (H_AL - .15))), 1, 1, C_SOLTO, mat_=M["tela_alambrado"])
    barra("Alambrado_Travessa", (xs[0], ya, FZ + H_AL), (xs[-1], ya, FZ + H_AL), .025, M["galvanizado_tubo"], C_SOLTO, seg=8)
    barra("Alambrado_Travessa", (xs[0], ya, FZ + .1), (xs[-1], ya, FZ + .1), .02, M["galvanizado_tubo"], C_SOLTO, seg=8)

# ------------------------------------------------------------------ mini horta escolar (patio, entre o jacaranda e a passarela)
# Tres canteiros elevados de alvenaria com terra vermelha; fileiras de alface, couve e cebolinha; placa pintada e regador.
M.update({"alface": mat("Folha_Alface", "#7bb243", .7), "couve": mat("Folha_Couve", "#2f6b34", .65),
          "cebolinha": mat("Folha_Cebolinha", "#3f8f3a", .6), "regador": mat("Regador_Plastico", "#2e8b57", .5),
          "placa_madeira": mat("Placa_Madeira_Pintada", "#f3efe2", .7)})
HX_, HY_ = -15.0, -28.0                                          # centro da horta
for k, dx in enumerate((-2.6, 0.0, 2.6)):
    cx = HX_ + dx
    box("Horta_Canteiro_%d" % k, (1.4, 3.2, .4), (cx, HY_, FZ + .2), M["muro"], C_PAT, bevel=.02)
    box("Horta_Canteiro_%d_Terra" % k, (1.2, 3.0, .02), (cx, HY_, FZ + .4), M["terra"], C_PAT)
    tipo = ("alface", "couve", "cebolinha")[k]
    for i in range(2):
        for j in range(6):
            px, py = cx + (i - .5) * .55, HY_ - 1.25 + j * .5 + rnd.uniform(-.05, .05)
            if tipo == "alface":
                esfera("Horta_Alface", .13, (px, py, FZ + .47), M["alface"], C_SOLTO, sub=1, esc=(1, 1, .55))
                esfera("Horta_Alface", .08, (px, py, FZ + .53), M["alface"], C_SOLTO, sub=1, esc=(1, 1, .7))
            elif tipo == "couve":
                cyl("Horta_Couve_Talo", .015, .02, .28, (px, py, FZ + .55), M["couve"], C_SOLTO, seg=6)
                for a in range(5):
                    ang = a * 2 * PI / 5 + rnd.uniform(0, .5)
                    esfera("Horta_Couve_Folha", .11, (px + .09 * math.cos(ang), py + .09 * math.sin(ang), FZ + .62 + rnd.uniform(0, .12)), M["couve"], C_SOLTO, sub=1, esc=(1.2, 1.2, .25))
            else:
                for a in range(6):
                    barra("Horta_Cebolinha", (px, py, FZ + .41), (px + rnd.uniform(-.05, .05), py + rnd.uniform(-.05, .05), FZ + .41 + rnd.uniform(.18, .3)), .006, M["cebolinha"], C_SOLTO, seg=4)
box("Horta_Placa", (1.2, .04, .45), (HX_ - 4.4, HY_ - 1.2, FZ + 1.05), M["placa_madeira"], C_SOLTO, bevel=.01)
for sx in (-1, 1): box("Horta_Placa_Pe", (.06, .06, .9), (HX_ - 4.4 + sx * .5, HY_ - 1.2, FZ + .45), M["mad_cl"], C_SOLTO)
texto("Horta_Placa_Texto", "HORTA ESCOLAR", .1, (HX_ - 4.4, HY_ - 1.225, FZ + 1.1), "-y", M["texto_pr"], C_SOLTO)
torno("Horta_Regador", [(0, 0), (.13, 0), (.14, .26), (.11, .28), (0, .28)], M["regador"], C_SOLTO, pos=(HX_ + 4.2, HY_ - 1.2, FZ), seg=14)
barra("Horta_Regador_Bico", (HX_ + 4.3, HY_ - 1.2, FZ + .12), (HX_ + 4.55, HY_ - 1.2, FZ + .32), .015, M["regador"], C_SOLTO, seg=6)
# ------------------------------------------------------------------ refeitorio e cozinha (ala oeste dos pilotis)
# Todo CIEP tem refeitorio no terreo: mesas longas de formica com bancos, balcao termico de inox com passa-prato e a
# cozinha industrial ao fundo (azulejo, fogao de 6 bocas com coifa, caldeiroes, bancada e pia de inox, geladeira industrial).
# Medidas e posicao ESTIMADAS (entre as colunas dos pilotis, x -47 .. -25).
M.update({"formica": mat("Formica_Bege", "#e6dcc4", .45), "fogao": mat("Fogao_Industrial_Preto", "#1b1b1c", .5, .3),
          "panela": mat("Aluminio_Panela", "#b8bbbe", .3, .9)})
box("Refeitorio_Piso", (22.0, 20.0, .004), (-36.0, 11.0, FZ + .003), M["piso"], C_GAL)
def _mesa_refeitorio():
    box("tampo", (3.0, .8, .03), (0, 0, .74), M["formica"], T, bevel=.008)
    for sx in (-1, 1):
        for sy in (-1, 1): _tb((sx * 1.35, sy * .3, 0), (sx * 1.35, sy * .3, .725), .02, M["grafite"])
        _tb((sx * 1.35, -.3, .1), (sx * 1.35, .3, .1), .015, M["grafite"])
        box("banco", (3.0, .3, .04), (0, sx * .72, .45), M["formica"], T, bevel=.006)
        for bx in (-1.3, 0, 1.3): _tb((bx, sx * .72, 0), (bx, sx * .72, .43), .018, M["grafite"])
        _tb((-1.3, sx * .72, .06), (1.3, sx * .72, .06), .014, M["grafite"])
for x in (-42.5, -37.5, -32.5, -27.5):
    for y in (2.4, 5.0, 7.6, 10.2):
        por("Refeitorio_Mesa", "mesa_refeitorio", _mesa_refeitorio, x, y, FZ, 0, C_MOV)
# cozinha: x -47 .. -37, y 14,5 .. 21,5; passa-prato na parede da frente e porta na lateral
KX0, KX1, KY0, KY1 = -47.0, -37.0, 14.5, 21.5
parede("Cozinha_Frente", (KX0, KY0), (KX1, KY0), M["azulejo"], C_GAL, vaos=[(1.5, 8.5, .95, 2.0)])
parede("Cozinha_Lateral", (KX1, KY0), (KX1, KY1), M["azulejo"], C_GAL, vaos=[(1.0, 1.9, 0, 2.1)])
parede("Cozinha_Fundos", (KX0, KY1), (KX1, KY1), M["azulejo"], C_GAL)
parede("Cozinha_Oeste", (KX0, KY0), (KX0, KY1), M["azulejo"], C_GAL)
box("Cozinha_Piso", (KX1 - KX0, KY1 - KY0, .004), ((KX0 + KX1) / 2, (KY0 + KY1) / 2, FZ + .005), M["granito"], C_GAL)
box("Cozinha_Porta", (.04, .9, 2.08), (KX1, KY0 + 1.45, FZ + 1.04), M["porta_azul"], C_GAL)
texto("Refeitorio_Placa", "REFEITÓRIO", .22, (-42.0, KY0 - .11, FZ + 2.45), "-y", M["texto_pr"], C_SOLTO)
box("Refeitorio_Cardapio", (1.0, .02, .7), (-46.2 + 0.0, KY0 - .11, FZ + 1.6), M["quadro_branco"], C_SOLTO)
texto("Refeitorio_Cardapio_Titulo", "CARDÁPIO", .07, (-46.2, KY0 - .125, FZ + 1.85), "-y", M["texto_pr"], C_SOLTO)
for k in range(5): box("Refeitorio_Cardapio_Linha", (rnd.uniform(.4, .8), .005, .025), (-46.25, KY0 - .125, FZ + 1.72 - k * .1), M["preto"], C_SOLTO)
# balcao termico de inox (lado do refeitorio), com tampa de vidro e trilho para bandeja
box("Refeitorio_Balcao", (7.0, .7, .88), (-42.0, KY0 - .45, FZ + .44), M["inox"], C_MOV, bevel=.01)
for k in range(6): box("Refeitorio_Balcao_Cuba", (1.0, .5, .02), (-44.9 + k * 1.15, KY0 - .45, FZ + .885), M["metal"], C_SOLTO)
box("Refeitorio_Balcao_Vidro", (7.0, .01, .45), (-42.0, KY0 - .78, FZ + 1.15), M["vidro_porta"], C_SOLTO)
for k in range(4): barra("Refeitorio_Balcao_Vidro_Suporte", (-45.4 + k * 2.27, KY0 - .78, FZ + .88), (-45.4 + k * 2.27, KY0 - .78, FZ + 1.38), .01, M["inox"], C_SOLTO, seg=6)
for z in (.82, .9): barra("Refeitorio_Trilho_Bandeja", (-45.5, KY0 - .95, FZ + z), (-38.5, KY0 - .95, FZ + z), .014, M["inox"], C_SOLTO, seg=8)
for k in range(12): box("Refeitorio_Bandeja", (.45, .32, .02), (-38.2 + (k % 2) * .01, KY0 - .95, FZ + .02 + k * .025), M["lix_amar"] if "lix_amar" in M else M["papel_am"], C_SOLTO)
# dentro da cozinha
box("Cozinha_Fogao", (1.8, .9, .85), (-43.5, KY1 - .6, FZ + .425), M["fogao"], C_MOV)
for k in range(6): torno("Cozinha_Fogao_Boca", [(.12, FZ + .855), (.17, FZ + .855), (.17, FZ + .87), (.12, FZ + .87)], M["metal"], C_SOLTO, pos=(-44.1 + (k % 3) * .6, KY1 - .82 + (k // 3) * .45, 0), seg=12)
for k, (dx, r_, h) in enumerate(((-.6, .3, .45), (.6, .26, .38))):
    torno("Cozinha_Caldeirao", [(0, 0), (r_, 0), (r_, h), (r_ + .02, h), (r_ + .02, h - .02), (r_ - .01, h - .02)], M["panela"], C_SOLTO, pos=(-43.5 + dx, KY1 - .6, FZ + .87), seg=20)
box("Cozinha_Coifa", (2.2, 1.1, .5), (-43.5, KY1 - .6, FZ + 2.2), M["inox"], C_MOV)
box("Cozinha_Coifa_Duto", (.4, .4, .45), (-43.5, KY1 - .3, FZ + 2.7), M["inox"], C_SOLTO)
box("Cozinha_Bancada", (3.2, .7, .9), (-39.4, KY1 - .5, FZ + .45), M["inox"], C_MOV, bevel=.008)
box("Cozinha_Pia_Cuba", (.6, .45, .05), (-38.6, KY1 - .5, FZ + .88), M["metal"], C_SOLTO)
barra("Cozinha_Torneira", (-38.6, KY1 - .2, FZ + .9), (-38.6, KY1 - .2, FZ + 1.25), .015, M["metal_cromo"], C_SOLTO, seg=8)
barra("Cozinha_Torneira_Bica", (-38.6, KY1 - .2, FZ + 1.25), (-38.6, KY1 - .45, FZ + 1.15), .012, M["metal_cromo"], C_SOLTO, seg=8)
box("Cozinha_Geladeira", (1.4, .75, 2.0), (-46.2, KY0 + 2.2, FZ + 1.0), M["inox"], C_MOV, bevel=.01)
for z in (.55, 1.5):
    for dx in (-.35, .35): box("Cozinha_Geladeira_Puxador", (.03, .04, .3), (-46.2 + dx * .2 + dx, KY0 + 2.2 + .39, FZ + z), M["metal_cromo"], C_SOLTO)
box("Cozinha_Prateleira", (2.4, .4, .03), (-41.0, KY1 - .3, FZ + 1.7), M["inox"], C_SOLTO)
for k in range(5): torno("Cozinha_Panela", [(0, 0), (.15, 0), (.15, .18), (.16, .18)], M["panela"], C_SOLTO, pos=(-42.0 + k * .5, KY1 - .3, FZ + 1.715), seg=14)
tubo("Luz_Cozinha", -41.0, 18.0, 45, col=C_GAL)
tubo("Luz_Cozinha", -44.0, 18.0, 45, col=C_GAL)
# ------------------------------------------------------------------ vida da escola: trabalhos de alunos, murais, desgaste
# Desenhos gerados aqui (casa, sol, arvore, bonequinho, coracao, linhas de "texto") em papel colorido; murais de cortica
# cheios nos corredores; sujeira no rodape; manchas de infiltracao no teto; lixeira cheia. Tudo em decalques leves.
def _mat_img(nome, arr, alfa=False):
    m = bpy.data.materials.new("Img_" + nome); nt = m.node_tree; b = nt.nodes.get("Principled BSDF")
    h, w = arr.shape[:2]; img = bpy.data.images.new(nome, w, h, alpha=alfa)
    rgba = np.ones((h, w, 4), np.float32); rgba[..., :arr.shape[2]] = arr
    img.pixels.foreach_set(np.flipud(rgba).ravel()); img.pack()
    t = nt.nodes.new("ShaderNodeTexImage"); t.image = img
    nt.links.new(t.outputs["Color"], b.inputs["Base Color"]); b.inputs["Roughness"].default_value = .9
    if alfa:
        nt.links.new(t.outputs["Alpha"], b.inputs["Alpha"])
        for attr, val in (("surface_render_method", "BLENDED"), ("blend_method", "BLEND")):
            try: setattr(m, attr, val)
            except Exception: pass
    return m
def tex_desenho(seed, W=128, H=160):
    r = np.random.default_rng(seed); yy, xx = np.mgrid[0:H, 0:W]
    papel = [hx(c) for c in ("#fbfaf4", "#fff3a8", "#ffd6e0", "#cfe6ff", "#d8f5cf", "#ffe2b8")][seed % 6]
    a = np.ones((H, W, 3)) * np.array(papel)
    giz = lambda: np.array(hx(r.choice(["#e0302a", "#2c64d8", "#1f9a3a", "#f2b51c", "#8a3fc0", "#ff7a1a", "#111111"])))
    def circ(cx, cy, rr, cor, cheio=True):
        d = np.hypot(xx - cx, yy - cy); a[(d < rr) if cheio else (np.abs(d - rr) < 1.6)] = cor
    def ret(x0, y0, x1, y1, cor): a[max(0, y0):y1, max(0, x0):x1] = cor
    def linha(x0, y0, x1, y1, cor, e=1.4):
        dx, dy = x1 - x0, y1 - y0; L = max(1e-3, (dx * dx + dy * dy) ** .5)
        t = np.clip(((xx - x0) * dx + (yy - y0) * dy) / (L * L), 0, 1)
        a[np.hypot(xx - (x0 + t * dx), yy - (y0 + t * dy)) < e] = cor
    for k in range(r.integers(2, 4)):                                   # "texto" no alto da folha
        y = 10 + k * 8; linha(12, y, r.integers(60, W - 12), y, np.array(hx("#2a2a2a")), 1.0)
    tipo = seed % 4
    ret(0, H - 22, W, H, np.array(hx("#47b04a")) * r.uniform(.8, 1))     # grama
    circ(r.integers(18, 40), 46, 11, np.array(hx("#f6c21c")))            # sol
    for k in range(8):
        ang = k * PI / 4; linha(29 + 14 * math.cos(ang), 46 + 14 * math.sin(ang), 29 + 20 * math.cos(ang), 46 + 20 * math.sin(ang), np.array(hx("#f6c21c")))
    if tipo in (0, 2):                                                  # casa
        c = giz(); ret(54, 84, 104, H - 22, c * .9 + .1)
        for t_ in np.linspace(0, 1, 30): linha(50 + 29 * t_, 84 - 26 * t_, 108 - 29 * t_, 84 - 26 * t_, np.array(hx("#c0392b")), 1.2)
        ret(72, 112, 86, H - 22, np.array(hx("#7a4a22")))
    if tipo in (1, 2):                                                  # bonequinho
        c = giz(); x0 = 30 if tipo == 2 else 64
        circ(x0, 92, 7, c, False); linha(x0, 99, x0, 120, c); linha(x0, 104, x0 - 10, 112, c); linha(x0, 104, x0 + 10, 112, c)
        linha(x0, 120, x0 - 8, 134, c); linha(x0, 120, x0 + 8, 134, c)
    if tipo == 3:                                                       # arvore e coracao
        ret(84, 100, 92, H - 22, np.array(hx("#6b4422"))); circ(88, 92, 16, np.array(hx("#2f8f3a")))
        circ(44, 100, 8, np.array(hx("#e0302a"))); circ(56, 100, 8, np.array(hx("#e0302a")))
        for t_ in np.linspace(0, 1, 20): linha(36 + 8 * t_, 102 + 14 * t_, 64 - 8 * t_, 102 + 14 * t_, np.array(hx("#e0302a")), 1.5)
    a *= (.94 + .06 * r.random((H, W)))[..., None]
    return np.clip(a, 0, 1)
def tex_cartaz(seed, W=160, H=208):
    """Cartaz de cartolina de trabalho escolar: titulo grande, colagens e texto."""
    r = np.random.default_rng(seed + 50); yy, xx = np.mgrid[0:H, 0:W]
    a = np.ones((H, W, 3)) * np.array(hx(["#f7f2e6", "#ffe066", "#a8d8ff", "#ffb3c7", "#b8f0b0"][seed % 5]))
    cor_t = hx(["#d62828", "#1d4ed8", "#15803d"][seed % 3])           # letras do titulo (blocos coloridos)
    for j in range(r.integers(5, 9)):
        x0 = 12 + j * 16; a[14:34, x0:x0 + 11] = cor_t
    for k in range(4):                                                  # colagens (fotos/recortes)
        x0, y0 = r.integers(10, W - 60), r.integers(46, H - 70)
        a[y0:y0 + r.integers(30, 50), x0:x0 + r.integers(36, 56)] = np.array(hx(r.choice(["#6b9ac4", "#e9c46a", "#e76f51", "#2a9d8f", "#9d4edd"])))
    for k in range(8):
        y = H - 60 + k * 6; a[y:y + 2, 14:r.integers(70, W - 14)] = hx("#333333")
    a *= (.95 + .05 * r.random((H, W)))[..., None]
    return np.clip(a, 0, 1)
def tex_rodape(W=512, H=64, seed=9):
    """Sujeira de uso no pe da parede: faixa escura que some para cima, com marcas de sapato e mochila."""
    r = np.random.default_rng(seed); yy, xx = np.mgrid[0:H, 0:W]; yy = yy / H; xx = xx / W
    al = .2 * np.clip(1 - yy / .55, 0, 1) ** 2 * (.6 + .4 * np.sin(xx * 23 + r.uniform(0, 6)) ** 2)
    for _ in range(0):                                                  # (sem riscos de sapato: pareciam listras na parede)
        x0, y0 = r.uniform(0, 1), r.uniform(.05, .5); L = r.uniform(.01, .05)
        m = (np.abs(yy - y0) < .025) & (xx > x0) & (xx < x0 + L); al[m] = np.maximum(al[m], r.uniform(.35, .7))
    al = np.clip(al * (.7 + .3 * r.random((H, W))), 0, 1)
    rgba = np.zeros((H, W, 4)); rgba[..., 0], rgba[..., 1], rgba[..., 2] = .17, .15, .13; rgba[..., 3] = al
    return rgba
def tex_infiltracao(S=256, seed=4):
    """Mancha de infiltracao no teto: aneis amarronzados irregulares."""
    r = np.random.default_rng(seed); yy, xx = (np.mgrid[0:S, 0:S] - S / 2) / (S / 2)
    ang = np.arctan2(yy, xx); d = np.hypot(xx, yy) * (1 + .18 * np.sin(ang * 3 + r.uniform(0, 6)) + .1 * np.sin(ang * 7 + r.uniform(0, 6)))
    al = np.clip(1 - d, 0, 1) ** .6 * .35
    for rr in (.45, .7, .9): al = np.maximum(al, .55 * np.exp(-((d - rr) / .03) ** 2))
    al *= (d < 1)
    rgba = np.zeros((S, S, 4)); rgba[..., 0], rgba[..., 1], rgba[..., 2] = .45, .34, .2; rgba[..., 3] = np.clip(al, 0, 1)
    return rgba
DESENHOS = [_mat_img("desenho_aluno_%d" % k, tex_desenho(k)) for k in range(8)]
CARTAZES = [_mat_img("cartaz_trabalho_%d" % k, tex_cartaz(k)) for k in range(5)]
M_RODAPE = _mat_img("sujeira_rodape_alpha", tex_rodape(), True)
M_INFILTRA = _mat_img("infiltracao_teto_alpha", tex_infiltracao(), True)
rv = random.Random(77)
def mural(nome, x, y, vir, zf):
    """Mural de cortica de 1,4 x 0,9 m com moldura e 6 a 8 trabalhos presos."""
    s = 1 if vir == "+y" else -1
    box(nome, (1.4, .02, .9), (x, y + s * .011, zf + 1.95), M["cortica"], C_SOLTO)
    for dz in (-.46, .46): box(nome + "_Moldura", (1.44, .03, .03), (x, y + s * .013, zf + 1.95 + dz), M["metal"], C_SOLTO)
    for k in range(rv.randint(6, 8)):
        quadro(nome + "_Desenho", (x + rv.uniform(-.55, .55), y + s * (.024 + .001 * k), zf + 1.95 + rv.uniform(-.25, .25)), vir, .26, .32, rv.choice(DESENHOS), C_SOLTO)
def cartaz(nome, x, y, vir, zf):
    s = 1 if vir == "+y" else -1
    quadro(nome, (x, y + s * .012, zf + 1.85 + rv.uniform(-.08, .08)), vir, .5, .65, rv.choice(CARTAZES), C_SOLTO)
def enfeitar(trechos, y_parede, vir, zf, nome):
    s = 1 if vir == "+y" else -1; y = y_parede + s * .1
    for k, (a, b) in enumerate(trechos):
        L = b - a; x = a + .3
        quadro(nome + "_Sujeira_Rodape", ((a + b) / 2, y + s * .004, zf + .2), vir, L, .4, M_RODAPE, C_SOLTO)
        while x < b - .3:
            if b - .3 - x >= 1.6: mural(nome + "_Mural", x + .7, y, vir, zf); x += 1.4 + rv.uniform(.4, 1.0)
            elif b - .3 - x >= .6: cartaz(nome + "_Cartaz", x + .25, y, vir, zf); x += .5 + rv.uniform(.3, .6)
            else: break
# corredor do terreo (y 10 .. 13): trechos livres entre portas, extintores e placas
enfeitar([(-19.5, -16.2), (-13.7, -9.0), (-4.6, 11.7)], YC0, "+y", FZ, "Corredor_Frente")
enfeitar([(-14.8, -10.3), (-7.8, -4.5), (-.8, 5.7), (8.2, 15.2)], YC1, "-y", FZ, "Corredor_Fundos")
# corredor do 1o andar (y 9,5 .. 12,5)
enfeitar([(10.5, 13.7), (16.2, 21.0), (26.2, 33.7), (36.2, 39.5)], PC0, "+y", P1Z, "Pav1_Frente")
enfeitar([(10.5, 13.7), (16.2, 19.5)], PC1, "-y", P1Z, "Pav1_Fundos")
# manchas de infiltracao no teto (corredor do terreo e sala 202) - decalque horizontal virado para baixo
for k, (x, y, z, t) in enumerate(((-12.0, 11.6, FZ + PD - .006, 1.3), (7.5, 11.2, FZ + PD - .006, .9), (26.0, 4.0, P1Z + PD - .04, 1.1))):
    adesivo("Teto_Infiltracao_%d" % k, lambda u, v, x=x, y=y, z=z, t=t: Vector((x + (u - .5) * t, y - (v - .5) * t, z)), 1, 1, C_SOLTO, mat_=M_INFILTRA)
# lixeira cheia no corredor, com papel amassado em cima e um no chao
lixeira("Corredor_Lixeira_Cheia", 10.6, YC0 + .38, 0, M["lix_azul"], col=C_SOLTO)
for k in range(5): esfera("Corredor_Papel_Amassado", .045, (10.6 + rv.uniform(-.1, .1), YC0 + .38 + rv.uniform(-.1, .1), FZ + .76 + rv.uniform(0, .06)), M["papel"], C_SOLTO, sub=1)
esfera("Corredor_Papel_Amassado", .045, (10.95, YC0 + .62, FZ + .045), M["papel"], C_SOLTO, sub=1)
# ------------------------------------------------------------------ acabamento dos interiores (pedido do autor, 11/11)
# 1) sombra de contato nos cantos: faixa escura que some, no piso junto as paredes, no teto junto as paredes e embaixo das
#    carteiras (tira o aspecto de maquete; o lightmap sozinho nao tem resolucao para esse escurecimento fino)
def tex_canto(W=64, H=32, forca=.5):
    v = (np.mgrid[0:H, 0:W][0] / (H - 1))[::-1]                     # v = 0 na parede (linha de baixo da imagem)
    rgba = np.zeros((H, W, 4)); rgba[..., :3] = (.06, .055, .05); rgba[..., 3] = forca * (1 - v) ** 2.2
    return rgba
def tex_blob(S=64, forca=.42):
    yy, xx = (np.mgrid[0:S, 0:S] - (S - 1) / 2) / ((S - 1) / 2); d = np.clip(np.hypot(xx, yy), 0, 1)
    rgba = np.zeros((S, S, 4)); rgba[..., :3] = (.05, .045, .04); rgba[..., 3] = forca * (1 - d) ** 1.6
    return rgba
M_CANTO = _mat_img("sombra_canto_alpha", tex_canto(), True)
M_CANTO_TETO = _mat_img("sombra_canto_teto_alpha", tex_canto(forca=.3), True)
M_BLOB = _mat_img("sombra_blob_alpha", tex_blob(), True)
def faixa_canto(nome, a, b, eixo, linha, s, z, larg=.42, m=None):
    """Faixa horizontal ao longo de uma parede: eixo 'x' (parede em y = linha) ou 'y' (parede em x = linha); s = lado da sala."""
    if eixo == "x": f = lambda u, v: Vector((a + (b - a) * u, linha + s * v * larg, z))
    else: f = lambda u, v: Vector((linha + s * v * larg, a + (b - a) * u, z))
    adesivo(nome, f, 1, 1, C_SOLTO, mat_=m or M_CANTO)
def cantos_sala(nome, x0, x1, y0, y1, zp, zt, rec=.1):
    for z, m, d in ((zp + .004, M_CANTO, "Piso"), (zt - .004, M_CANTO_TETO, "Teto")):
        faixa_canto("Sujeira_Canto_%s_%s_S" % (nome, d), x0 + rec, x1 - rec, "x", y0 + rec, 1, z, m=m)
        faixa_canto("Sujeira_Canto_%s_%s_N" % (nome, d), x0 + rec, x1 - rec, "x", y1 - rec, -1, z, m=m)
        faixa_canto("Sujeira_Canto_%s_%s_O" % (nome, d), y0 + rec, y1 - rec, "y", x0 + rec, 1, z, m=m)
        faixa_canto("Sujeira_Canto_%s_%s_L" % (nome, d), y0 + rec, y1 - rec, "y", x1 - rec, -1, z, m=m)
for nome, x0, x1, y0, y1 in (("Sala_201", 10.0, 20.0, .5, PC0), ("Sala_202", 20.0, 30.0, .5, PC0), ("Sala_203", 30.0, 40.0, .5, PC0), ("Sala_204", 10.0, 20.0, PC1, PROF - .5)):
    cantos_sala(nome, x0, x1, y0, y1, P1Z + .022, P1Z + PD1 - .03)
    ys = [y0 + 1.6 + k * 1.25 for k in range(int((y1 - y0 - 2.4) / 1.25) + 1)]
    fyp = PC0 - .4 if y1 <= PC0 else PC1 + .4
    ys = ys[:-1] if abs(fyp - y1) < abs(fyp - y0) else ys[1:]
    for x in [x0 + 2.8 + k * 1.5 for k in range(5)]:
        for y in ys:                                                # sombra embaixo da carteira e da cadeira
            adesivo(nome + "_Sujeira_Sombra_Carteira", lambda u, v, x=x, y=y: Vector((x + .2 + (u - .5) * 1.25, y + (v - .5) * .75, P1Z + .025)), 1, 1, C_SOLTO, mat_=M_BLOB)
cantos_sala("Sala_104", 2.0, 12.0, YC1, BY1, FZ + .004, FZ + PD - .03)
cantos_sala("Recepcao", -10.0, -2.0, BY0, YC0, FZ + .004, FZ + PD)
cantos_sala("Direcao", -2.0, 6.0, BY0, YC0, FZ + .008, FZ + PD)      # acima do piso proprio da sala
cantos_sala("Corredor_Terreo", -20.0, 20.0, YC0, YC1, FZ + .006, FZ + PD)
for y, s_ in ((PC0, 1), (PC1, -1)):                                 # corredor do 1o andar (o fundo so ate o hall da rampa)
    b_ = 40.0 if s_ == 1 else 20.0
    faixa_canto("Sujeira_Canto_Pav1_Piso_%d" % s_, 10.1, b_ - .1, "x", y + s_ * .1, s_, P1Z + .026)
    faixa_canto("Sujeira_Canto_Pav1_Teto_%d" % s_, 10.1, b_ - .1, "x", y + s_ * .1, s_, Z2 - .4, m=M_CANTO_TETO)

# 2) janelas basculantes de vidro com caixilho de aluminio (salas do 1o andar acessiveis), por dentro, na frente da persiana
M.update({"aluminio_jan": mat("Caixilho_Aluminio", "#b8bcc0", .35, .6), "vidro_basc": mat("Vidro_Basculante", "#d3e0e4", .06, alpha=.32)})
def basculante(nome, xc, y_in, zc, W, H, s):
    """Caixilho com 3 vaos e travessa no meio; em cada meio-vao, 3 laminas de vidro basculantes (abertas ~14 graus)."""
    A = M["aluminio_jan"]
    for dz in (-H / 2, H / 2, 0): box(nome + "_Caixilho", (W, .05, .045), (xc, y_in, zc + dz), A, C_SOLTO)
    for dx in (-W / 2, -W / 6, W / 6, W / 2): box(nome + "_Caixilho", (.045, .05, H), (xc + dx, y_in, zc), A, C_SOLTO)
    bw = W / 3 - .05; hh = (H / 2 - .05) / 3
    for i in range(3):
        cx = xc - W / 3 + i * W / 3
        for meio in (-1, 1):
            for k in range(3):
                zl = zc + meio * (H / 4) + (k - 1) * hh
                box(nome + "_Lamina", (bw, .006, hh * .96), (cx, y_in + s * .03, zl), M["vidro_basc"], C_SOLTO, rot=(s * .25, 0, 0))
                box(nome + "_Lamina_Perfil", (bw, .012, .012), (cx, y_in + s * .03, zl - hh * .47), A, C_SOLTO)
        box(nome + "_Alavanca", (.02, .03, .12), (cx + bw / 2 - .06, y_in + s * .045, zc - H / 4), A, C_SOLTO, bevel=.004)
for fy, lado in ((0.0, -1), (PROF, 1)):
    zc_ = Z1 + PISO / 2; zb_ = zc_ - .05 - JH / 2; Hj = JH - .92
    for k in range(NM):
        xc = X0 + MOD * (k + .5)
        if PX0 < xc < PX1 and (fy == 0.0 or xc < 20.0):
            basculante("Sala_Janela_Basculante_%d_%d" % (k, lado), xc, fy - lado * .16, zb_ + .92 + Hj / 2, JW - .14, Hj - .04, -lado)
# persiana de laminas ABERTAS nas salas acessiveis (pedido do autor, 30/11): no lugar da imagem de persiana fechada, laminas
# de verdade inclinadas ~35 graus; o sol da manha (que bate na fachada da frente, y = 0) passa entre elas e o bake grava as
# faixas de luz no chao e nas carteiras. Por fora continua parecendo persiana.
M.update({"lamina_pers": mat("Persiana_Lamina", "#e6e8e4", .55)})
_n_lam = 0
for fy, lado in ((0.0, -1), (PROF, 1)):
    zc_ = Z1 + PISO / 2; zb_ = zc_ - .05 - JH / 2; Hj = JH - .92
    for k in range(NM):
        xc = X0 + MOD * (k + .5)
        if not (PX0 < xc < PX1 and (fy == 0.0 or xc < 20.0)): continue
        for o in [o for o in bpy.data.objects if o.type == "MESH" and o.name.startswith("Fachada_Janela")]:
            c_ = sum((o.matrix_world @ v.co for v in o.data.vertices), Vector()) / max(1, len(o.data.vertices))   # a malha vem em coordenada de mundo
            if not (abs(c_.x - xc) < .6 and abs(c_.y - fy) < .3 and Z1 < c_.z < Z2): continue
            if o.name.startswith("Fachada_Janela_Externa"):                   # vista da rua continua igual (pedido do autor, 01/12):
                for v_ in ("visible_shadow", "visible_diffuse", "visible_glossy", "visible_transmission"): setattr(o, v_, False)   # nao barra o sol nem a luz
                continue                                                      # (de dentro ela some: material de um lado so)
            bpy.data.objects.remove(o, do_unlink=True)
        for j in range(int((Hj - .08) / .075)):
            box("Sala_Persiana_Lamina", (JW - .16, .07, .004), (xc, fy - lado * .1, zb_ + .92 + .06 + j * .075), M["lamina_pers"], C_SOLTO,
                rot=(lado * math.radians(48), 0, 0)); _n_lam += 1
        for dx in (-(JW - .16) / 2 + .15, (JW - .16) / 2 - .15):          # cordoes da persiana
            box("Sala_Persiana_Cordao", (.004, .004, Hj - .06), (xc + dx, fy - lado * .1, zb_ + .92 + Hj / 2), M["lamina_pers"], C_SOLTO)
        box("Sala_Persiana_Trilho", (JW - .12, .06, .04), (xc, fy - lado * .1, zb_ + .92 + Hj - .02), M["aluminio_jan"], C_SOLTO)
say("[SALA] persianas abertas: %d laminas" % _n_lam)

# 3) portas das salas do 1o andar: batente de madeira pintada; folhas abertas (202, 203, 204) com macaneta e marca de mao
M.update({"batente": mat("Batente_Madeira_Pintada", "#e8e4d8", .55)})
tex_mao = tex_blob(32, forca=.28)
M_MAO = _mat_img("marca_mao_alpha", tex_mao, True)
for (a, b), y, s_, folha in (((14.5, 15.4), PC0, -1, False), ((24.5, 25.4), PC0, -1, True), ((34.5, 35.4), PC0, -1, True), ((14.5, 15.4), PC1, 1, True)):
    for x in (a - .03, b + .03): box("Pav1_Porta_Batente", (.06, .26, 2.13), (x, y, P1Z + 1.065), M["batente"], C_PAV)
    box("Pav1_Porta_Batente", (b - a + .12, .26, .06), ((a + b) / 2, y, P1Z + 2.13), M["batente"], C_PAV)
    if folha:                                                        # folha aberta para dentro da sala, encostada a parede
        yf = y + s_ * (.13 + .45)
        box("Pav1_Porta_Folha", (.04, .9, 2.08), (a + .03, yf, P1Z + 1.05), M["porta_amarela"], C_MOV)
        for sx in (-1, 1):
            box("Pav1_Porta_Macaneta", (.016, .12, .018), (a + .03 + sx * .045, yf + s_ * .33, P1Z + 1.02), M["metal"], C_SOLTO, bevel=.005)
            cyl("Pav1_Porta_Roseta", .028, .028, .012, (a + .03 + sx * .026, yf + s_ * .4, P1Z + 1.02), M["metal"], C_SOLTO, rot=(0, PI / 2, 0), seg=12)
            adesivo("Pav1_Porta_Sujeira_Mao", lambda u, v, sx=sx, yf=yf, s_=s_: Vector((a + .03 + sx * .0215, yf + s_ * .36 + (u - .5) * .3, P1Z + 1.02 + (v - .5) * .4)), 1, 1, C_SOLTO, mat_=M_MAO)

# portas do corredor (compensado liso pintado): marca de mao junto a macaneta e encardido no pe da porta
for x, y, s_ in ((-14.95, YC0, 1), (12.95, YC0, 1), (-9.05, YC1, -1), (-2.05, YC1, -1), (16.45, YC1, -1)):
    f_ = y + s_ * .029
    adesivo("Porta_Fechada_Sujeira_Mao", lambda u, v, x=x, f_=f_: Vector((x + .3 + (u - .5) * .3, f_, FZ + 1.05 + (v - .5) * .45)), 1, 1, C_SOLTO, mat_=M_MAO)
    adesivo("Porta_Fechada_Sujeira_Pe", lambda u, v, x=x, f_=f_: Vector((x + (u - .5) * .86, f_, FZ + .02 + v * .3)), 1, 1, C_SOLTO, mat_=M_RODAPE)
# 5) sujeira de parede por adesivo (pedido do autor, 27/11): umidade subindo do piso, infiltracao descendo do teto,
#    mofo no alto dos banheiros e mao encardida ao lado das portas das salas. Cada adesivo procura a parede com um raio
#    (cola na superficie real, sem coordenada chutada); se o raio nao achar parede perto, o adesivo e pulado.
def _ruido(H, W, cel, seed):
    r = np.random.default_rng(seed); g = r.random((H // cel + 2, W // cel + 2))
    yy, xx = np.mgrid[0:H, 0:W] / cel; y0, x0 = yy.astype(int), xx.astype(int); fy, fx = yy - y0, xx - x0
    fy, fx = fy * fy * (3 - 2 * fy), fx * fx * (3 - 2 * fx)
    return (g[y0, x0] * (1 - fx) + g[y0, x0 + 1] * fx) * (1 - fy) + (g[y0 + 1, x0] * (1 - fx) + g[y0 + 1, x0 + 1] * fx) * fy
def _bordas(W, H, m=.12):                                           # some nas laterais (adesivo sem recorte reto)
    xx = np.mgrid[0:H, 0:W][1] / (W - 1); return np.clip(np.minimum(xx, 1 - xx) / m, 0, 1) ** 1.5
def tex_umidade(seed, W=320, H=160, de_cima=False):
    """Umidade: mancha amarronzada com borda irregular e linha de sal mais escura (sobe do piso ou desce do teto)."""
    yy, xx = np.mgrid[0:H, 0:W]; v = 1 - yy / (H - 1); u = xx / (W - 1)      # v = 0 embaixo
    if de_cima: v = 1 - v
    r = np.random.default_rng(seed); n = _ruido(H, W, 18, seed); n2 = _ruido(H, W, 5, seed + 1)
    borda = .5 + .14 * np.sin(u * 7 + r.uniform(0, 6)) + .08 * np.sin(u * 19 + r.uniform(0, 6)) + .18 * (n - .5)
    if de_cima:                                                     # escorridos descendo
        for _ in range(5):
            c = r.uniform(.15, .85); borda = borda + r.uniform(.12, .3) * np.exp(-((u - c) / r.uniform(.006, .02)) ** 2)
    dentro = np.clip((borda - v) / np.maximum(borda, .05), 0, 1)
    al = .4 * dentro ** .45 * (.6 + .4 * n2) + .14 * np.exp(-((v - borda) / .035) ** 2)      # mancha cheia; borda so um pouco mais forte
    al *= _bordas(W, H, .18)
    rgba = np.zeros((H, W, 4)); rgba[..., 0], rgba[..., 1], rgba[..., 2] = .38, .32, .22; rgba[..., 3] = np.clip(al, 0, .5)
    return rgba
def tex_mofo(seed, S=200):
    """Mofo: pintas escuras agrupadas, mais densas no centro, sobre um veu esverdeado."""
    r = np.random.default_rng(seed); yy, xx = (np.mgrid[0:S, 0:S] - S / 2) / (S / 2)
    d = np.hypot(xx * .8, yy) * (1 + .25 * (_ruido(S, S, 25, seed) - .5)); cai = np.clip(1 - d, 0, 1) ** 1.2
    al = .16 * cai * _ruido(S, S, 12, seed + 3)
    for _ in range(420):
        cx, cy = r.normal(0, .38, 2); rr = r.uniform(.006, .022) * S
        px, py = int((cx + 1) * S / 2), int((cy + 1) * S / 2)
        if 0 <= px < S and 0 <= py < S:
            m = (np.mgrid[0:S, 0:S][1] - px) ** 2 + (np.mgrid[0:S, 0:S][0] - py) ** 2 < rr * rr
            al[m] = np.maximum(al[m], r.uniform(.3, .75) * cai[py, px] ** .5)
    rgba = np.zeros((S, S, 4)); rgba[..., 0], rgba[..., 1], rgba[..., 2] = .09, .1, .075; rgba[..., 3] = np.clip(al, 0, .8)
    return rgba
def tex_maos(seed, W=96, H=150):
    """Encardido de mao na parede: varias marcas ovais sobrepostas, mais forte no meio da altura."""
    r = np.random.default_rng(seed); yy, xx = np.mgrid[0:H, 0:W]; al = np.zeros((H, W))
    for _ in range(9):
        cx, cy = r.uniform(.3, .7) * W, r.normal(.5, .15) * H; a, b = r.uniform(.12, .2) * W, r.uniform(.07, .12) * H
        al = np.maximum(al, r.uniform(.18, .34) * np.clip(1 - ((xx - cx) / a) ** 2 - ((yy - cy) / b) ** 2, 0, 1) ** .8)
    al *= .7 + .3 * _ruido(H, W, 6, seed)
    rgba = np.zeros((H, W, 4)); rgba[..., 0], rgba[..., 1], rgba[..., 2] = .2, .17, .13; rgba[..., 3] = np.clip(al, 0, .5)
    return rgba
M_UMIDADE = [_mat_img("umidade_parede_%d_alpha" % k, tex_umidade(30 + k), True) for k in range(3)]
M_INFILT_PAREDE = [_mat_img("infiltracao_parede_%d_alpha" % k, tex_umidade(40 + k, de_cima=True), True) for k in range(2)]
M_MOFO = []
M_MAO_PAREDE = _mat_img("mao_parede_alpha", tex_maos(60), True)
bpy.context.view_layer.update(); _dg = bpy.context.evaluated_depsgraph_get(); _n_parede = [0, 0]
def adesivo_parede(nome, origem, direcao, larg, alt, z_base, m, max_dist=4.0):
    """Raio horizontal de 'origem' (x, y) na 'direcao' (dx, dy) na altura do meio do adesivo; cola na parede achada."""
    zc = z_base + alt / 2; o = Vector((origem[0], origem[1], zc)); d = Vector((direcao[0], direcao[1], 0)).normalized()
    ok, loc, nor, _i, ob, _m = scene.ray_cast(_dg, o, d, distance=max_dist)
    if not ok or abs(nor.z) > .2 or (ob and ob.name.startswith(("Sujeira", "Img_"))):
        _n_parede[1] += 1; say("[SUJEIRA] %s: parede nao achada (%s)" % (nome, ob.name if ok and ob else "-")); return
    nor = Vector((nor.x, nor.y, 0)).normalized()
    if nor.dot(d) > 0: nor = -nor
    du = Vector((0, 0, 1)).cross(nor).normalized(); c = loc + nor * .006
    adesivo(nome, lambda u, v: c + du * (u - .5) * larg + Vector((0, 0, (v - .5) * alt)), 1, 1, C_SOLTO, mat_=m)
    _n_parede[0] += 1
yc_t, yc_1 = (YC0 + YC1) / 2, (PC0 + PC1) / 2
# umidade subindo do piso (trechos de parede livres dos corredores; abaixo dos murais)
for k, (x, y0, dy, L, zf) in enumerate(((-12.5, yc_t, 1, 1.6, FZ), (2.8, yc_t, 1, 1.8, FZ), (11.6, yc_t, 1, 1.3, FZ),
                                         (-11.3, yc_t, -1, 1.5, FZ), (7.2, yc_t, -1, 2.0, FZ),
                                         (29.5, yc_1, -1, 1.6, P1Z), (17.8, yc_1, 1, 1.2, P1Z))):
    adesivo_parede("Sujeira_Umidade_%d" % k, (x, y0), (0, dy), L, .85, zf + .005, M_UMIDADE[k % 3])
# infiltracao descendo do teto pela parede
for k, (x, y0, dy, L, zt) in enumerate(((6.4, yc_t, 1, 1.4, FZ + PD), (19.0, yc_1, -1, 1.2, P1Z + PD1), (-16.5, yc_t, -1, 1.1, FZ + PD))):
    adesivo_parede("Sujeira_Infiltracao_Parede_%d" % k, (x, y0), (0, dy), L, .9, zt - .92, M_INFILT_PAREDE[k % 2])
# mofo no alto das paredes dos banheiros (acima das divisorias das cabines)
for k, (o, d, L) in enumerate(()):                                # (mofo retirado a pedido do autor: as pintas ficaram artificiais)
    adesivo_parede("Sujeira_Mofo_%d" % k, o, d, L, .7, FZ + PD - .78, M_MOFO[k % 2])
# mao encardida na parede ao lado das portas das salas de cima (lado da macaneta e do batente)
for a, b, y, dy in ((14.5, 15.4, PC0, -1), (24.5, 25.4, PC0, -1), (34.5, 35.4, PC0, -1), (14.5, 15.4, PC1, 1)):
    for x in (a - .32, b + .32):
        adesivo_parede("Sujeira_Mao_Parede", (x, yc_1), (0, dy), .34, .55, P1Z + .95, M_MAO_PAREDE)
say("[SUJEIRA] adesivos de parede: %d colados, %d pulados" % tuple(_n_parede))
# 6) desgaste de uso (pedido do autor, 27/11): caminho gasto no chao, manchas, cadeira arrastada, rodape e encosto de
#    cadeira na parede do fundo das salas, placas do forro manchadas / faltando / soltas.
def tex_desgaste(seed, W=256, H=64):
    """Caminho gasto: faixa escurecida no meio, sem borda definida, irregular ao longo do comprimento."""
    yy, xx = np.mgrid[0:H, 0:W]; u = xx / (W - 1); v = yy / (H - 1)
    n = _ruido(H, W, 14, seed); n2 = _ruido(H, W, 4, seed + 7)
    c = .5 + .12 * np.sin(u * 5 + seed) ; larg = .2 + .06 * (n - .5)
    al = .17 * np.exp(-((v - c) / larg) ** 2) * (.5 + .5 * n) * (.8 + .2 * n2)
    al *= np.clip(np.minimum(u, 1 - u) / .15, 0, 1) ** 1.5
    rgba = np.zeros((H, W, 4)); rgba[..., 0], rgba[..., 1], rgba[..., 2] = .7, .69, .65; rgba[..., 3] = al * .8      # piso escuro gasto fica CLARO e fosco
    return rgba
def tex_mancha_piso(seed, S=128):
    """Mancha seca no piso (liquido derramado): forma irregular, borda um pouco mais escura."""
    r = np.random.default_rng(seed); yy, xx = (np.mgrid[0:S, 0:S] - S / 2) / (S / 2); ang = np.arctan2(yy, xx)
    d = np.hypot(xx, yy * 1.25) * (1 + .12 * np.sin(ang * 3 + r.uniform(0, 6)) + .06 * np.sin(ang * 5 + r.uniform(0, 6)) + .12 * (_ruido(S, S, 10, seed) - .5))
    al = .13 * (d < .7) * (.6 + .4 * _ruido(S, S, 6, seed + 1)) + .18 * np.exp(-((d - .7) / .045) ** 2)
    rgba = np.zeros((S, S, 4)); rgba[..., 0], rgba[..., 1], rgba[..., 2] = .62, .58, .5; rgba[..., 3] = np.clip(al, 0, .3)          # residuo seco (claro no piso escuro)
    return rgba
def tex_arrasto(seed, W=160, H=128):
    """Marcas de cadeira arrastada: riscos finos curtos, quase paralelos, em pares (os dois pes da cadeira)."""
    r = np.random.default_rng(seed); yy, xx = np.mgrid[0:H, 0:W]; al = np.zeros((H, W))
    for _ in range(7):
        y0 = r.uniform(.2, .8) * H; x0, x1 = sorted(r.uniform(.05, .95, 2) * W); curva = r.uniform(-8, 8)
        for dy in (0, r.uniform(14, 22)):
            t = np.clip((xx - x0) / max(x1 - x0, 1), 0, 1); yc = y0 + dy + curva * (t - .5) ** 2 * 4
            al = np.maximum(al, r.uniform(.2, .4) * np.exp(-((yy - yc) / 1.1) ** 2) * ((xx > x0) & (xx < x1)) * (.6 + .4 * np.sin(t * PI)))
    al *= .7 + .3 * _ruido(H, W, 5, seed)
    rgba = np.zeros((H, W, 4)); rgba[..., 0], rgba[..., 1], rgba[..., 2] = .72, .71, .68; rgba[..., 3] = np.clip(al, 0, .4)          # risco claro no piso escuro
    return rgba
def tex_encosto(seed, W=512, H=64):
    """Encosto de cadeira na parede: borroes cinzentos curtos numa faixa, alguns riscos horizontais."""
    r = np.random.default_rng(seed); yy, xx = np.mgrid[0:H, 0:W]; al = np.zeros((H, W))
    for _ in range(14):
        cx, cy = r.uniform(.04, .96) * W, r.normal(.5, .12) * H; a, b = r.uniform(.02, .05) * W, r.uniform(.12, .22) * H
        al = np.maximum(al, r.uniform(.12, .26) * np.clip(1 - ((xx - cx) / a) ** 2 - ((yy - cy) / b) ** 2, 0, 1) ** .7)
    for _ in range(6):
        y0, x0 = r.uniform(.3, .7) * H, r.uniform(0, .9) * W; L = r.uniform(.03, .08) * W
        al = np.maximum(al, r.uniform(.2, .35) * np.exp(-((yy - y0) / .8) ** 2) * ((xx > x0) & (xx < x0 + L)))
    al *= (.7 + .3 * _ruido(H, W, 6, seed)) * _bordas(W, H, .05)
    rgba = np.zeros((H, W, 4)); rgba[..., 0], rgba[..., 1], rgba[..., 2] = .2, .19, .18; rgba[..., 3] = np.clip(al, 0, .4)
    return rgba
def tex_placa_manchada(seed, S=128):
    """Placa de forro com infiltracao: aneis amarelados irregulares, presos dentro da placa."""
    r = np.random.default_rng(seed); yy, xx = (np.mgrid[0:S, 0:S] - S / 2) / (S / 2); ang = np.arctan2(yy - r.uniform(-.3, .3), xx - r.uniform(-.3, .3))
    d = np.hypot(xx - r.uniform(-.25, .25), yy - r.uniform(-.25, .25)) * (1 + .2 * np.sin(ang * 3 + r.uniform(0, 6)) + .15 * (_ruido(S, S, 12, seed) - .5)) / r.uniform(.7, 1.0)
    al = np.clip(1 - d, 0, 1) ** .7 * .32
    for rr in (.5, .78): al = np.maximum(al, .42 * np.exp(-((d - rr) / .035) ** 2) * (d < 1))
    al *= np.clip(np.minimum(np.minimum(xx + 1, 1 - xx), np.minimum(yy + 1, 1 - yy)) / .04, 0, 1)   # nao passa da placa
    rgba = np.zeros((S, S, 4)); rgba[..., 0], rgba[..., 1], rgba[..., 2] = .58, .45, .22; rgba[..., 3] = np.clip(al, 0, .6)
    return rgba
def tex_vao_forro(S=64):
    """Vao de placa faltando: escuro, um pouco menos escuro no meio (laje la em cima)."""
    yy, xx = (np.mgrid[0:S, 0:S] - S / 2) / (S / 2); al = .93 - .1 * np.clip(1 - np.hypot(xx, yy), 0, 1)
    rgba = np.zeros((S, S, 4)); rgba[..., 0], rgba[..., 1], rgba[..., 2] = .045, .043, .04; rgba[..., 3] = al
    return rgba
M_DESGASTE = [_mat_img("desgaste_piso_%d_alpha" % k, tex_desgaste(70 + k), True) for k in range(3)]
M_MANCHA_PISO = [_mat_img("mancha_piso_%d_alpha" % k, tex_mancha_piso(80 + k), True) for k in range(3)]
M_ARRASTO = [_mat_img("arrasto_cadeira_%d_alpha" % k, tex_arrasto(90 + k), True) for k in range(2)]
M_ENCOSTO = _mat_img("encosto_cadeira_alpha", tex_encosto(95), True)
M_PLACA = [_mat_img("placa_forro_manchada_%d_alpha" % k, tex_placa_manchada(100 + k), True) for k in range(3)]
M_VAO_FORRO = _mat_img("vao_forro_alpha", tex_vao_forro(), True)
_n_uso = [0, 0]
def _raio_ate(o, d, dist):
    """ray_cast que atravessa adesivos ja colados (Sujeira_*, Img_*) e acha a superficie de verdade."""
    o = o.copy()
    for _ in range(6):
        ok, loc, nor, _i, ob, _m = scene.ray_cast(_dg, o, d, distance=dist)
        if not ok or not (ob and ob.name.startswith(("Sujeira", "Img_", "Teto_Infiltracao"))): return ok, loc, nor, ob
        o = loc + d * .002
    return False, None, None, None
def adesivo_chao(nome, x, y, larg, comp, ang, m, z_ref, folga=.0025):
    """Adesivo deitado no piso, girado 'ang' (rad) em z; o piso e achado com raio de cima para baixo."""
    ok, loc, nor, ob = _raio_ate(Vector((x, y, z_ref + .6)), Vector((0, 0, -1)), 1.2)
    if not ok or nor.z < .9 or abs(loc.z - z_ref) > .08:
        _n_uso[1] += 1; say("[USO] %s: piso nao achado (%s)" % (nome, ob.name if ok and ob else "-")); return
    z = loc.z + folga; ca, sa = math.cos(ang), math.sin(ang)
    adesivo(nome, lambda u, v: Vector((x + ca * (u - .5) * larg - sa * (v - .5) * comp, y + sa * (u - .5) * larg + ca * (v - .5) * comp, z)), 1, 1, C_SOLTO, mat_=m)
    _n_uso[0] += 1
def adesivo_parede_baixo(nome, origem, direcao, larg, alt, z_base, m, z_raio, max_dist=3.0):
    """Como adesivo_parede, mas acha a parede com o raio numa altura livre (z_raio, acima das carteiras) e cola em z_base."""
    d = Vector((direcao[0], direcao[1], 0)).normalized()
    ok, loc, nor, ob = _raio_ate(Vector((origem[0], origem[1], z_raio)), d, max_dist)
    if not ok or abs(nor.z) > .2:
        _n_uso[1] += 1; say("[USO] %s: parede nao achada (%s)" % (nome, ob.name if ok and ob else "-")); return
    nor = Vector((nor.x, nor.y, 0)).normalized()
    if nor.dot(d) > 0: nor = -nor
    du = Vector((0, 0, 1)).cross(nor).normalized(); c = Vector((loc.x, loc.y, z_base + alt / 2)) + nor * .007
    adesivo(nome, lambda u, v: c + du * (u - .5) * larg + Vector((0, 0, (v - .5) * alt)), 1, 1, C_SOLTO, mat_=m)
    _n_uso[0] += 1
ru = random.Random(1127)
# caminho gasto no meio dos corredores (terreo y 10..13, 1o andar y 9,5..12,5)
for k, x in enumerate(range(-17, 18, 5)):
    adesivo_chao("Sujeira_Caminho_Terreo_%d" % k, x + ru.uniform(-.3, .3), (YC0 + YC1) / 2 + ru.uniform(-.25, .25), 5.6, 1.5, 0, M_DESGASTE[k % 3], FZ)
for k, x in enumerate(range(13, 38, 5)):
    adesivo_chao("Sujeira_Caminho_Pav1_%d" % k, x + ru.uniform(-.3, .3), (PC0 + PC1) / 2 + ru.uniform(-.2, .2), 5.6, 1.4, 0, M_DESGASTE[(k + 1) % 3], P1Z)
# desgaste na frente e logo depois das portas das salas de cima (quem entra e sai pisa sempre no mesmo lugar)
for k, (a, b, y, s_) in enumerate(((14.5, 15.4, PC0, -1), (24.5, 25.4, PC0, -1), (34.5, 35.4, PC0, -1), (14.5, 15.4, PC1, 1))):
    adesivo_chao("Sujeira_Porta_Corredor_%d" % k, (a + b) / 2, y - s_ * .55, 1.3, .9, PI / 2, M_DESGASTE[k % 3], P1Z)
    adesivo_chao("Sujeira_Porta_Sala_%d" % k, (a + b) / 2 + .2, y + s_ * .75, 1.6, 1.0, PI / 2 + ru.uniform(-.3, .3), M_DESGASTE[(k + 2) % 3], P1Z)
# manchas secas de liquido derramado
for k, (x, y, zr, t) in enumerate(((4.4, 12.1, FZ, .4), (31.2, 11.6, P1Z, .6),      # uma mancha so em cada corredor (pedido do autor, 01/12)
                                    (13.1, 4.6, P1Z, .35), (27.4, 6.8, P1Z, .4), (37.0, 2.6, P1Z, .5), (16.6, 17.5, P1Z, .4))):
    adesivo_chao("Sujeira_Mancha_Piso_%d" % k, x, y, t * 1.2, t, ru.uniform(0, PI), M_MANCHA_PISO[k % 3], zr)
# salas de cima: cadeira arrastada (atras de parte das carteiras), rodape e encosto de cadeira na parede do fundo
for nome, x0, x1, y0, y1 in (("Sala_201", 10.0, 20.0, .5, PC0), ("Sala_202", 20.0, 30.0, .5, PC0), ("Sala_203", 30.0, 40.0, .5, PC0), ("Sala_204", 10.0, 20.0, PC1, PROF - .5)):
    yc = (y0 + y1) / 2
    for j in range(0):                                            # riscos de cadeira retirados a pedido do autor (30/11)
        adesivo_chao("Sujeira_Arrasto_%s" % nome, x0 + 2.8 + ru.randrange(5) * 1.5 + .75 + ru.uniform(-.15, .15), y0 + 1.6 + ru.uniform(0, y1 - y0 - 3.2),
                     .8, .64, ru.uniform(-.4, .4), M_ARRASTO[j % 2], P1Z, folga=.0015)
    for j, (ya, yb) in enumerate(((y0 + .6, yc - .4), (yc + .4, y1 - .6))):
        adesivo_parede_baixo("Sujeira_Rodape_%s" % nome, (x1 - 1.2, (ya + yb) / 2), (1, 0), yb - ya, .32, P1Z + .025, M_RODAPE, P1Z + 1.3)
        adesivo_parede_baixo("Sujeira_Encosto_%s" % nome, (x1 - 1.2, (ya + yb) / 2 + ru.uniform(-.3, .3)), (1, 0), min(2.2, yb - ya), .28, P1Z + .66, M_ENCOSTO, P1Z + 1.3)
say("[USO] chao e parede: %d colados, %d pulados" % tuple(_n_uso))
# bagunca de sala usada: papel amassado e lapis caidos entre as carteiras
for nome, x0, x1, y0, y1 in (("Sala_201", 10.0, 20.0, .5, PC0), ("Sala_202", 20.0, 30.0, .5, PC0), ("Sala_203", 30.0, 40.0, .5, PC0), ("Sala_204", 10.0, 20.0, PC1, PROF - .5)):
    for j in range(ru.randint(3, 5)):
        esfera(nome + "_Papel_Amassado_Chao", .04, (ru.uniform(x0 + 2.4, x1 - 1.0), ru.uniform(y0 + 1.2, y1 - 1.2), P1Z + .058), M["papel"], C_SOLTO, sub=1,
               esc=(1, ru.uniform(.8, 1.1), ru.uniform(.75, .9)))
    for j in range(2):
        cyl(nome + "_Lapis_Chao", .0035, .0035, .17, (ru.uniform(x0 + 2.4, x1 - 1.0), ru.uniform(y0 + 1.2, y1 - 1.2), P1Z + .026), M["lapis"], C_SOLTO,
            rot=(PI / 2, 0, ru.uniform(0, PI)), seg=6)
# forro modular das salas: placas manchadas, uma faltando (vao escuro) e uma solta pendurada de um lado
def _celula_livre(x, y, zc):
    ok, loc, _n, ob = _raio_ate(Vector((x, y, zc - .7)), Vector((0, 0, 1)), 1.0)
    return ok and loc.z > zc - .013
_n_forro = [0, 0]
for nome, x0, x1, y0, y1, zf, especial in (("Sala_201", 10.0, 20.0, .5, PC0, P1Z, "solta"), ("Sala_202", 20.0, 30.0, .5, PC0, P1Z, None),
                                           ("Sala_203", 30.0, 40.0, .5, PC0, P1Z, "falta"), ("Sala_204", 10.0, 20.0, PC1, PROF - .5, P1Z, None),
                                           ("Sala_104", 2.0, 12.0, YC1, BY1, FZ, "falta")):
    zc = zf + (PD1 if zf == P1Z else PD) - .03; gx0, gy0, p = x0 + .2, y0 + .2, .625
    nx, ny = int((x1 - x0 - .2) / p), int((y1 - y0 - .2) / p)
    celulas = [(i, j) for i in range(1, nx - 1) for j in range(1, ny - 1)]; ru.shuffle(celulas)
    feitas = []
    for i, j in celulas:
        if len(feitas) >= (3 if especial else 4): break
        cx, cy = gx0 + (i + .5) * p - .1, gy0 + (j + .5) * p - .1                     # grade: x0 + .1 + k * passo
        if not _celula_livre(cx, cy, zc) or any(abs(i - a) + abs(j - b) < 2 for a, b in feitas): _n_forro[1] += 1; continue
        k = len(feitas); feitas.append((i, j))
        if especial and k == 0:                                                       # vao escuro (placa faltando ou solta)
            adesivo("Sujeira_Forro_Vao_%s" % nome, lambda u, v, cx=cx, cy=cy: Vector((cx + (v - .5) * .6, cy + (u - .5) * .6, zc - .002)), 1, 1, C_SOLTO, mat_=M_VAO_FORRO)
            if especial == "solta":                                                   # placa presa num lado, o outro caido ~10 cm
                r_ = vazio(nome + "_Forro_Placa_Solta", (cx - .3, cy, zc - .012), C_SOLTO, 0)
                r_.rotation_euler = (0, math.radians(10), 0)
                box(nome + "_Forro_Placa_Solta", (.6, .6, .012), (.3, 0, -.006), M["laje"], C_SOLTO, r_)
        else:
            adesivo("Sujeira_Forro_Placa_%s" % nome, lambda u, v, cx=cx, cy=cy: Vector((cx + (v - .5) * .6, cy + (u - .5) * .6, zc - .003)), 1, 1, C_SOLTO, mat_=M_PLACA[(k + len(nome)) % 3])
        _n_forro[0] += 1
say("[USO] forro: %d placas mexidas, %d celulas puladas (luminaria/eletroduto)" % tuple(_n_forro))
# 7) banheiro, cozinha, patio e fissuras (pedido do autor, 30/11)
def tex_ferrugem(seed, W=48, H=200):
    """Ferrugem escorrida da valvula: fio alaranjado que afina e some para baixo."""
    r = np.random.default_rng(seed); yy, xx = np.mgrid[0:H, 0:W]; v = yy / (H - 1); u = xx / (W - 1)       # v = 0 em cima
    c = .5 + .08 * np.sin(v * 9 + r.uniform(0, 6)); larg = .28 * (1 - .65 * v) + .02
    al = .5 * np.exp(-((u - c) / larg) ** 2) * (1 - v) ** .8 * (.6 + .4 * _ruido(H, W, 6, seed))
    rgba = np.zeros((H, W, 4)); rgba[..., 0], rgba[..., 1], rgba[..., 2] = .46, .25, .1; rgba[..., 3] = np.clip(al, 0, .55)
    return np.flipud(rgba)                                                    # _mat_img vira de novo: topo da imagem = topo do adesivo
def tex_gordura(seed, W=320, H=160):
    """Gordura de cozinha na parede: veu amarelado com pingos e respingos mais escuros."""
    r = np.random.default_rng(seed); yy, xx = np.mgrid[0:H, 0:W]; al = .2 * _ruido(H, W, 30, seed) * _bordas(W, H, .2)
    v = yy / (H - 1); al *= np.clip(1.2 - np.abs(v - .45) * 1.6, 0, 1)
    for _ in range(260):
        cx, cy, rr = r.uniform(.05, .95) * W, r.normal(.45, .2) * H, r.uniform(.6, 2.4)
        al = np.maximum(al, r.uniform(.25, .5) * np.clip(1 - ((xx - cx) ** 2 + (yy - cy) ** 2) / (rr * rr), 0, 1))
    rgba = np.zeros((H, W, 4)); rgba[..., 0], rgba[..., 1], rgba[..., 2] = .5, .38, .14; rgba[..., 3] = np.clip(al, 0, .55)
    return rgba
def tex_chiclete(seed, S=256):
    """Chiclete pisado no chao do patio: pintas escuras redondas e achatadas, espalhadas."""
    r = np.random.default_rng(seed); yy, xx = np.mgrid[0:S, 0:S]; al = np.zeros((S, S))
    for _ in range(45):
        cx, cy, rr = r.uniform(8, S - 8), r.uniform(8, S - 8), r.uniform(1.6, 3.6)
        al = np.maximum(al, r.uniform(.45, .75) * np.clip(1.4 - np.hypot((xx - cx) / 1.2, yy - cy) / rr, 0, 1))
    rgba = np.zeros((S, S, 4)); rgba[..., 0], rgba[..., 1], rgba[..., 2] = .17, .16, .15; rgba[..., 3] = np.clip(al, 0, .75)
    return rgba
def tex_folhas(seed, S=320):
    """Folhas secas caidas: elipses pequenas marrons e ocre, mais densas no meio (embaixo da copa)."""
    r = np.random.default_rng(seed); yy, xx = np.mgrid[0:S, 0:S]; rgba = np.zeros((S, S, 4))
    cores = ((.45, .3, .14), (.6, .44, .2), (.36, .25, .12), (.52, .4, .25))
    for _ in range(520):
        d = min(.95, abs(r.normal(0, .5))); a_ = r.uniform(0, 6.3); cx, cy = S / 2 + np.cos(a_) * d * S / 2, S / 2 + np.sin(a_) * d * S / 2
        if not (4 < cx < S - 4 and 4 < cy < S - 4): continue
        ang, a, b = r.uniform(0, PI), r.uniform(2.5, 4.5), r.uniform(1.2, 2.0); ca, sa = math.cos(ang), math.sin(ang)
        x0, x1, y0, y1 = int(cx - 6), int(cx + 7), int(cy - 6), int(cy + 7)
        px, py = xx[y0:y1, x0:x1] - cx, yy[y0:y1, x0:x1] - cy
        m = ((px * ca + py * sa) / a) ** 2 + ((-px * sa + py * ca) / b) ** 2 < 1
        cor = cores[r.integers(4)]; k = r.uniform(.85, 1.1)
        blk = rgba[y0:y1, x0:x1]; blk[m, 0], blk[m, 1], blk[m, 2], blk[m, 3] = cor[0] * k, cor[1] * k, cor[2] * k, .95
    return rgba
def tex_fissura(seed, S=200):
    """Fissura no reboco: linha fina escura que se ramifica, saindo do canto de baixo."""
    r = np.random.default_rng(seed); al = np.zeros((S, S))
    def risco(x, y, ang, n, w):
        alvo = ang
        for _ in range(n):
            ang += r.normal(0, .1) + (alvo - ang) * .04; x += math.cos(ang) * .7; y += math.sin(ang) * .7
            if not (1 < x < S - 2 and 1 < y < S - 2): return
            xi, yi = int(x), int(y); al[yi:yi + w, xi:xi + w] = np.maximum(al[yi:yi + w, xi:xi + w], .6 if w > 1 else .45)
            if w > 1 and r.random() < .008: risco(x, y, ang + r.choice((-1, 1)) * r.uniform(.5, .9), int(n * .35), 1)
    risco(S * .08, S * .95, -PI / 3.2, 330, 2)
    al = np.clip(al * (.6 + .4 * _ruido(S, S, 8, seed)), 0, .75)
    rgba = np.zeros((S, S, 4)); rgba[..., 0], rgba[..., 1], rgba[..., 2] = .2, .19, .18; rgba[..., 3] = al
    return rgba
M_FERRUGEM = _mat_img("ferrugem_escorrida_alpha", tex_ferrugem(110), True)
M_GORDURA = [_mat_img("gordura_cozinha_%d_alpha" % k, tex_gordura(115 + k), True) for k in range(2)]
M_CHICLETE = [_mat_img("chiclete_patio_%d_alpha" % k, tex_chiclete(120 + k), True) for k in range(2)]
M_FOLHAS = _mat_img("folhas_secas_alpha", tex_folhas(125), True)
M_FISSURA = [_mat_img("fissura_reboco_%d_alpha" % k, tex_fissura(130 + k), True) for k in range(3)]
_n_uso[:] = [0, 0]
# banheiro: ferrugem embaixo das valvulas (parede do fundo y = 19), rodape encardido e umidade embaixo da bancada
for k in range(3):
    x = -15.6 + k * 1.2
    adesivo_parede_baixo("Sujeira_Ferrugem_Valvula_%d" % k, (x, 18.0), (0, 1), .13, .6, FZ + .45, M_FERRUGEM, FZ + 2.2)
adesivo_parede_baixo("Sujeira_Rodape_Banheiro_L", (-13.0, 15.8), (1, 0), 2.6, .3, FZ + .005, M_RODAPE, FZ + 1.6)
adesivo_parede_baixo("Sujeira_Rodape_Banheiro_F", (-17.25, 14.2), (0, -1), 1.8, .3, FZ + .005, M_RODAPE, FZ + 1.6)
adesivo_parede_baixo("Sujeira_Umidade_Banheiro", (-18.6, 17.9), (-1, 0), 1.1, .6, FZ + .005, M_UMIDADE[1], FZ + 1.6)
# cozinha: gordura atras do fogao (entre o fogao e a coifa) e respingos atras da pia
adesivo_parede_baixo("Sujeira_Gordura_Fogao", (-43.5, 20.2), (0, 1), 2.3, 1.05, FZ + .88, M_GORDURA[0], FZ + 1.45)
adesivo_parede_baixo("Sujeira_Gordura_Pia", (-39.4, 20.2), (0, 1), 2.9, .55, FZ + .93, M_GORDURA[1], FZ + 1.3)
# patio: chiclete pisado na frente dos bancos e no caminho do portao; folhas secas embaixo dos jacarandas; poca seca
for k, (x, y) in enumerate(()):                                  # chiclete retirado a pedido do autor (30/11): pintas ficaram artificiais
    adesivo_chao("Sujeira_Chiclete_%d" % k, x + ru.uniform(-.3, .3), y, 2.6, 2.6, ru.uniform(0, PI), M_CHICLETE[k % 2], FZ, folga=.003)
# (folhas secas: modelo do autor, colocado junto das outras pecas do autor, depois de _malha_glb)
for k, (x, y, t) in enumerate(((-6.0, -14.0, 1.4), (9.0, -27.0, 1.1), (-17.0, -30.0, 1.6))):
    adesivo_chao("Sujeira_Poca_Seca_%d" % k, x, y, t * 1.3, t, ru.uniform(0, PI), M_MANCHA_PISO[k % 3], FZ, folga=.003)
# fissuras no reboco saindo do canto de cima das portas (corredor do terreo e do 1o andar)
for k, (x, yo, dy, zf) in enumerate(((-14.95 + .62, 11.5, -1, FZ), (12.95 + .62, 11.5, -1, FZ), (-9.05 - .62, 11.5, 1, FZ), (16.45 + .62, 11.5, 1, FZ),
                                     (15.4 + .3, (PC0 + PC1) / 2, -1, P1Z), (25.4 + .3, (PC0 + PC1) / 2, -1, P1Z))):
    adesivo_parede_baixo("Sujeira_Fissura_%d" % k, (x, yo), (0, dy), .55, .55, zf + 2.16, M_FISSURA[k % 3], zf + 2.45)
say("[USO] banheiro, cozinha, patio e fissuras: %d colados, %d pulados" % tuple(_n_uso))
# 4) teto: eletrodutos aparentes, caixas de passagem e detectores de fumaca (corredores e salas)
M.update({"detector": mat("Detector_Fumaca", "#f1f1ec", .4), "caixa_luz": mat("Caixa_Passagem", "#9a9d9f", .5, .3)})
def detector_fumaca(nome, x, y, z):
    cyl(nome + "_Base", .068, .068, .012, (x, y, z - .006), M["detector"], C_SOLTO, seg=24)
    cyl(nome + "_Grade", .056, .05, .022, (x, y, z - .023), M["caixa_luz"], C_SOLTO, seg=24)
    esfera(nome + "_Domo", .05, (x, y, z - .034), M["detector"], C_SOLTO, sub=2, esc=(1, 1, .38))
    for k in range(10):
        a = k / 10 * 2 * PI; box(nome + "_Fresta", (.004, .012, .016), (x + .057 * math.cos(a), y + .057 * math.sin(a), z - .022), M["preto"], C_SOLTO, rot=(0, 0, a))
    esfera(nome + "_Led", .005, (x + .03, y, z - .045), M["giro_verm"], C_SOLTO, sub=1)
def teto_instalacoes(nome, x0, x1, y_tubo, z, detectores):
    cyl(nome + "_Eletroduto_Teto", .016, .016, x1 - x0, ((x0 + x1) / 2, y_tubo, z - .02), M["pvc"], C_SOLTO, rot=(0, PI / 2, 0), seg=8)
    x = x0 + 2.5
    while x < x1 - 1:
        box(nome + "_Caixa_Passagem", (.11, .11, .05), (x, y_tubo, z - .028), M["caixa_luz"], C_SOLTO, bevel=.006); x += 5.0
    for xd, yd in detectores:
        detector_fumaca(nome + "_Detector_Fumaca", xd, yd, z)
teto_instalacoes("Corredor_Terreo", -19.6, 19.6, YC0 + .18, FZ + PD, [(x, (YC0 + YC1) / 2) for x in (-14.5, -4.5, 5.5, 15.5)])
teto_instalacoes("Pav1_Corredor", 10.2, 39.8, PC0 + .18, Z2 - .39, [(x, (PC0 + PC1) / 2) for x in (14.5, 24.5, 34.5)])
for nome, x0, x1, y0, y1 in (("Sala_201", 10.0, 20.0, .5, PC0), ("Sala_202", 20.0, 30.0, .5, PC0), ("Sala_203", 30.0, 40.0, .5, PC0), ("Sala_204", 10.0, 20.0, PC1, PROF - .5)):
    detector_fumaca(nome + "_Detector_Fumaca", (x0 + x1) / 2, (y0 + y1) / 2, P1Z + PD1 - .03)

# 5) banheiro masculino: papeleira de papel higienico em cada cabine e dispenser de alcool gel na entrada
for k in range(3):
    x = -15.6 + k * 1.2
    box("Banheiro_Papeleira_Higienica", (.12, .26, .26), (x - .52, 18.15, FZ + .72), M["branco"], C_SOLTO, bevel=.02)
box("Banheiro_Alcool_Gel", (.1, .06, .2), (-17.4, YC1 + .14, FZ + 1.3), M["branco"], C_SOLTO, bevel=.01)
box("Banheiro_Alcool_Gel_Visor", (.05, .005, .06), (-17.4, YC1 + .171, FZ + 1.3), M["lix_azul"], C_SOLTO)

# 6) patio: bebedouro externo, contentores de lixo com rodas (240 L) perto do refeitorio e mural de avisos na entrada
por("Bebedouro_Patio", "bebedouro", _bebedouro, 15.0, -.75, FZ, 0, C_MOV)
for k, cor in enumerate(("#2e7d32", "#1f5fb0", "#6b6f72")):
    x = -27.5 + k * .75; m_ = mat("Contentor_%d" % k, cor, .55)
    box("Contentor_Lixo_Corpo", (.58, .72, .95), (x, -1.0, FZ + .06 + .475), m_, C_SOLTO, bevel=.03)
    box("Contentor_Lixo_Tampa", (.62, .78, .05), (x, -1.03, FZ + 1.06), m_, C_SOLTO, bevel=.015)
    for sx in (-1, 1): cyl("Contentor_Lixo_Roda", .1, .1, .05, (x + sx * .26, -.62, FZ + .1), M["preto"], C_SOLTO, rot=(0, PI / 2, 0), seg=12)
# mural de avisos preso na parede da galeria, ao lado da entrada da recepcao (entre a porta e o bebedouro)
r = vazio("Mural_Entrada", (-4.65, BY0 - .15, FZ), C_SOLTO, 0)
box("Mural_Entrada_Quadro", (1.8, .04, 1.0), (0, 0, 1.55), M["cortica"], C_SOLTO, r)
box("Mural_Entrada_Moldura", (1.86, .05, .06), (0, 0, 2.08), M["metal"], C_SOLTO, r)
box("Mural_Entrada_Moldura", (1.86, .05, .06), (0, 0, 1.02), M["metal"], C_SOLTO, r)
for k in range(7):
    box("Mural_Entrada_Aviso", (rv.uniform(.22, .34), .006, rv.uniform(.26, .38)), (-.7 + k * .23 + rv.uniform(-.03, .03), -.026, 1.55 + rv.uniform(-.22, .22)), M[("papel", "papel_am", "papel_az")[k % 3]], C_SOLTO, r)
texto("Mural_Entrada_Texto", "AVISOS · CIEP", .1, (0, -.03, 2.0), "-y", M["texto_az"], C_SOLTO, r)

# ------------------------------------------------------------------ pecas refeitas pelo autor (12/11)
# As pecas exportadas por exportar_para_editar.py voltaram refeitas (modelos/<peca>_realista.glb). Cada uma entra no lugar
# exato da peca de codigo: o modelo esta na orientacao da peca de REFERENCIA (a primeira pelo nome, a mesma que foi exportada),
# centrado em X/Y com a base em z = 0; as outras copias recebem o mesmo encaixe com a rotacao (e o tamanho) delas.
# O objeto antigo fica (nome, colecao e pai: o treinamento acha os itens pelo nome) e so troca de malha; as partes extras somem.
import re as _re
_MATS_ANTES = set(m.name for m in bpy.data.materials)
def _mat_cortica():
    """Cortica de mural: graos de 3-5 mm em varios tons de marrom (Voronoi) com manchas suaves por cima (Noise)."""
    lin = lambda h: tuple((int(h[i:i + 2], 16) / 255) ** 2.2 for i in (1, 3, 5)) + (1,)
    m = bpy.data.materials.new("_Cortica_Proc"); nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    vo = nt.nodes.new("ShaderNodeTexVoronoi"); vo.inputs["Scale"].default_value = 240; vo.inputs["Randomness"].default_value = 1
    no = nt.nodes.new("ShaderNodeTexNoise"); no.inputs["Scale"].default_value = 25; no.inputs["Detail"].default_value = 6
    for n in (vo, no): nt.links.new(tc.outputs["Object"], n.inputs["Vector"])
    ra = nt.nodes.new("ShaderNodeValToRGB"); el = ra.color_ramp.elements
    el[0].position, el[0].color = 0, lin("#5a3a1c"); el[1].position, el[1].color = 1, lin("#d2a46c")
    for p, h in ((.35, "#8a5f34"), (.65, "#a97b48")): e = el.new(p); e.color = lin(h)
    nt.links.new(vo.outputs["Color"], ra.inputs["Fac"])
    rb = nt.nodes.new("ShaderNodeValToRGB"); rb.color_ramp.elements[0].color = (.72, .72, .72, 1); nt.links.new(no.outputs["Fac"], rb.inputs["Fac"])
    mx = nt.nodes.new("ShaderNodeMix"); mx.data_type = "RGBA"; mx.blend_type = "MULTIPLY"; mx.inputs[0].default_value = 1
    nt.links.new(ra.outputs["Color"], mx.inputs[6]); nt.links.new(rb.outputs["Color"], mx.inputs[7]); nt.links.new(mx.outputs[2], b.inputs["Base Color"])
    return m
def _refazer_textura(me, nome, px=2048):
    """A textura do modelo veio num atlas ruim (desenhos espremidos, muito espaco para as costas). Abre UV nova so com a
    FRENTE (+y) ocupando quase todo o quadro, costas e laterais minusculas, e grava a cor numa imagem nova de px x px."""
    ob = bpy.data.objects.new("_rebake", me); scene.collection.objects.link(ob)
    for o in bpy.context.view_layer.objects: o.select_set(False)
    bpy.context.view_layer.objects.active = ob; ob.select_set(True)
    mc = _mat_cortica(); me.materials.append(mc)           # placa de cortica (a maior face da frente): grao procedural fino
    for f in me.polygons:                                  # no lugar do borrao que vinha no atlas
        if f.normal.y > .7 and f.area > .3: f.material_index = len(me.materials) - 1
    uv0 = me.uv_layers[0]; uv0.active_render = True; uvn = me.uv_layers.new(name="Rebake"); me.uv_layers.active = uvn
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=.003)
    bm = bmesh.from_edit_mesh(me); lu = bm.loops.layers.uv["Rebake"]
    ys = [v.co.y for v in bm.verts]; ym = (min(ys) + max(ys)) / 2      # frente = metade +y da caixa (algumas faces dos desenhos vem com a normal
                                                           # invertida; a media dos vertices caia na frente e a cortica ia para as costas)
    for f in bm.faces:
        if abs(f.normal.y) < .7 or f.calc_center_median().y < ym:      # costas, laterais e espessura: quase sem resolucao
            c = sum((l[lu].uv for l in f.loops), Vector((0, 0))) / len(f.loops)
            for l in f.loops: l[lu].uv = c + (l[lu].uv - c) * .05
    bmesh.update_edit_mesh(me)
    bpy.ops.uv.select_all(action="SELECT"); bpy.ops.uv.pack_islands(rotate=True, margin=.002)
    bpy.ops.object.mode_set(mode="OBJECT")
    img = bpy.data.images.new("rebake_" + nome, px, px)
    for m in me.materials:
        if m and m.node_tree:
            n = m.node_tree.nodes.new("ShaderNodeTexImage"); n.image = img; m.node_tree.nodes.active = n
    eng = scene.render.engine; scene.render.engine = "CYCLES"; amos = scene.cycles.samples; scene.cycles.samples = 8      # 8: suaviza o grao
    bpy.ops.object.bake(type="DIFFUSE", pass_filter={"COLOR"}, margin=6, use_clear=True)
    scene.render.engine = eng; scene.cycles.samples = amos
    f_ = os.path.join(AQUI, "modelos", "_rebake_%s.jpg" % nome); img.filepath_raw = f_; img.file_format = "JPEG"; img.save()
    img = bpy.data.images.load(f_); img.pack(); img.name = "rebake_" + nome      # JPG embutido no .blend (o PNG gerado tinha 4,6 MB)
    nm = bpy.data.materials.new("Modelo_" + nome); bsdf = nm.node_tree.nodes["Principled BSDF"]
    t = nm.node_tree.nodes.new("ShaderNodeTexImage"); t.image = img; nm.node_tree.links.new(t.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = .75; bsdf.inputs["Metallic"].default_value = 0
    me.materials.clear(); me.materials.append(nm)
    me.uv_layers.remove(me.uv_layers[0]); me.uv_layers[0].name = "UVMap"
    bpy.data.objects.remove(ob, do_unlink=True)
def _malha_glb(arq, mats=None, sem_mat=None, dec=None, giro=0, rebake=False):
    cam = os.path.join(AQUI, "modelos", arq)
    if not os.path.exists(cam): return None
    antes = set(bpy.data.objects); bpy.ops.import_scene.gltf(filepath=cam)
    novos = [o for o in bpy.data.objects if o not in antes]; ms = [o for o in novos if o.type == "MESH"]
    bpy.context.view_layer.update()
    for o in ms:
        if dec:
            md = o.modifiers.new("dec", "DECIMATE"); md.ratio = dec
            me = bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get())); o.modifiers.clear()
        else: me = o.data.copy()
        mw = o.matrix_world.copy(); me.transform(mw)
        if mw.determinant() < 0: me.flip_normals()
        o.data = me; o.parent = None; o.matrix_world = Matrix.Identity(4)
    for o in novos:
        if o.type != "MESH": bpy.data.objects.remove(o, do_unlink=True)
    with bpy.context.temp_override(active_object=ms[0], selected_objects=ms, selected_editable_objects=ms):
        bpy.ops.object.join()
    me = ms[0].data; bpy.data.objects.remove(ms[0], do_unlink=True); me.name = "Autor_" + os.path.splitext(arq)[0]
    if rebake: _refazer_textura(me, os.path.splitext(arq)[0])
    if giro: me.transform(Matrix.Rotation(giro, 4, "Z"))                       # frente do modelo virada para o outro lado
    if not me.materials and sem_mat: me.materials.append(sem_mat)
    for i, m in enumerate(me.materials):
        if m is None: me.materials[i] = sem_mat; continue
        base = _re.sub(r"\.\d+$", "", m.name)
        troca = next((v for k_, v in (mats or {}).items() if k_ == base), None)
        if troca: me.materials[i] = troca
        elif base != m.name and base in _MATS_ANTES: me.materials[i] = bpy.data.materials[base]      # mesmo material da cena (texturas CC0)
        elif m.node_tree and any(nd.type == "TEX_IMAGE" and nd.image and nd.image.size[0] > 1 for nd in m.node_tree.nodes):
            m.name = "Modelo_%s_%d" % (os.path.splitext(arq)[0], i)                                      # o pipeline mantem a UV e a imagem
            for nd in m.node_tree.nodes:                 # imagens com nome do arquivo (as placas vem todas com "BaseColor")
                if nd.type == "TEX_IMAGE" and nd.image and not nd.image.name.startswith(("rebake_", "autor_")):
                    nd.image.name = "autor_%s_%s" % (os.path.splitext(arq)[0], _re.sub(r"\.\d+$", "", nd.image.name))
    vs_ = [v.co for v in me.vertices]                    # tamanho real da peca: o pipeline escolhe a resolucao da textura por ele
    if vs_:
        tam = max(max(v[i] for v in vs_) - min(v[i] for v in vs_) for i in range(3))
        for m in me.materials:
            if m and m.name.startswith("Modelo_"): m["tam_max"] = max(float(m.get("tam_max", 0)), tam)
    return me
def _caixa_local(o):
    xs, ys, zs = zip(*[tuple(c) for c in o.bound_box]); return Vector((max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs)))
def trocar_peca(arq, copias, mats=None, sem_mat=None, cor=None, dec=None, giro=0, virar=None, rebake=False, girar_acaso=False, escala=1):
    """copias: lista de grupos (listas de objetos); o 1o objeto de cada grupo fica com a malha nova."""
    copias = [g for g in copias if g]
    if not copias: say("[AUTOR] %s: peca de codigo nao encontrada" % arq); return
    me = _malha_glb(arq, mats, sem_mat, dec, giro, rebake)
    if me is None: say("[AUTOR] %s: arquivo nao encontrado" % arq); return
    bpy.context.view_layer.update()
    ref = copias[0]; pts = [o.matrix_world @ Vector(c) for o in ref for c in o.bound_box]
    desl = Matrix.Translation(((min(p.x for p in pts) + max(p.x for p in pts)) / 2, (min(p.y for p in pts) + max(p.y for p in pts)) / 2, min(p.z for p in pts)))
    base = ref[0].matrix_world.inverted() @ desl; dref = _caixa_local(ref[0]); variantes = {}
    for g in copias:
        a = g[0]; d = _caixa_local(a)
        S = Matrix.Diagonal([d[i] / dref[i] if dref[i] > 1e-4 and d[i] > 1e-4 else 1 for i in range(3)] + [1])
        mw = a.matrix_world @ (Matrix.Rotation(PI, 4, "Z") if virar and virar(g) != virar(ref) else Matrix.Identity(4)) @ S @ base @ Matrix.Scale(escala, 4)      # parede do outro lado; escala em torno da base do modelo
        m_ = me
        if cor and a.data.materials:                     # cadernos: cada um mantem a cor da capa que tinha
            c0 = a.data.materials[0]
            if c0.name not in variantes:
                variantes[c0.name] = me.copy()
                for i, m in enumerate(variantes[c0.name].materials):
                    if m and m.name.startswith(cor): variantes[c0.name].materials[i] = c0
            m_ = variantes[c0.name]
        if girar_acaso:                                  # plantas: cada pe girado ao acaso em torno do proprio centro
            gp = [o.matrix_world @ Vector(c) for o in g for c in o.bound_box]; cg = Vector(((min(p.x for p in gp) + max(p.x for p in gp)) / 2, (min(p.y for p in gp) + max(p.y for p in gp)) / 2, 0))
            mw = Matrix.Translation(cg) @ Matrix.Rotation(random.uniform(0, 2 * PI), 4, "Z") @ Matrix.Translation(-cg) @ mw
        for o in g[1:]: bpy.data.objects.remove(o, do_unlink=True)
        a.modifiers.clear(); a.data = m_; a.matrix_world = mw
    say("[AUTOR] %s: %d copia(s) trocada(s)" % (arq, len(copias)))
def _obs(rx): return sorted((o for o in bpy.data.objects if o.type == "MESH" and _re.match(rx, o.name)), key=lambda o: o.name)
def _cada(rx): return [[o] for o in _obs(rx)]
def _dados(nome): return [[o] for o in sorted((o for o in bpy.data.objects if o.type == "MESH" and o.data.name == nome), key=lambda o: o.name)]

trocar_peca("carteira_fnde_sujo_realista.glb", _dados("Peca_carteira_fnde"))
trocar_peca("bebedouro_inox_sujo_realista.glb", _dados("Peca_bebedouro"))
trocar_peca("caderno_realista.glb", _cada(r"^Sala_\d+_Caderno(\.\d+)?$"), mats={"Material": M["papel"]}, cor="Caderno_Capa")
trocar_peca("lapis_realista.glb", _cada(r"^Sala_\d+_Lapis(\.\d+)?$"))
trocar_peca("caldeirao_sujo_realista.glb", _cada(r"^Cozinha_Caldeirao(\.\d+)?$"))
trocar_peca("celular_realista.glb", [_obs(r"^I_Celular_Print_Corpo") + _obs(r"^I_Celular_Print_Tela")])
trocar_peca("cardapio_refeitorio_realista.glb", [_obs(r"^Refeitorio_Cardapio")])
for o in [o for o in bpy.data.objects if o.name.startswith("Refeitorio_Bandeja")]: bpy.data.objects.remove(o, do_unlink=True)   # pilha do chao saiu:
                                                               # as mesmas 12 bandejas vao espalhadas nas mesas (pedido do autor, 01/12)
trocar_peca("horta_canteiro_realista.glb", [_obs(r"^Horta_Canteiro_%d(\.\d+)?$" % k) + _obs(r"^Horta_Canteiro_%d_Terra" % k) for k in range(3)], sem_mat=M["muro"])
trocar_peca("cartaz_corredor_realista.glb", _cada(r"^Corredor_Frente_Cartaz(\.\d+)?$")[:1], giro=PI)
trocar_peca("cartaz_corredor_2_realista.glb", [[o] for o in _obs(r"^(Corredor_Frente|Pav1_Frente)_Cartaz(\.\d+)?$") if o.name != "Corredor_Frente_Cartaz"], giro=PI)      # os outros cartazes dos corredores
trocar_peca("cartaz_corredor_2_realista.glb", _cada(r"^(Corredor_Fundos|Pav1_Fundos)_Cartaz(\.\d+)?$"))      # parede do fundo: virados para o outro lado
trocar_peca("banco_patio_sujo_realista.glb", [sorted([c for c in o.children if c.type == "MESH"], key=lambda c: not c.name.startswith("Banco_Patio_Tampo"))
                                         for o in sorted(bpy.data.objects, key=lambda o: o.name) if o.type == "EMPTY" and _re.match(r"^Banco_Patio(\.\d+)?$", o.name)])
trocar_peca("pia_cozinha_sujo_realista.glb", _cada(r"^Cozinha_Pia_Cuba(\.\d+)?$"))
trocar_peca("fogao_sujo_realista.glb", [_obs(r"^Cozinha_Fogao(\.\d+)?$") + _obs(r"^Cozinha_Fogao_Boca")])
trocar_peca("geladeira_sujo_realista.glb", [_obs(r"^Cozinha_Geladeira(\.\d+)?$") + _obs(r"^Cozinha_Geladeira_Puxador")])
_gel = bpy.data.objects.get("Cozinha_Geladeira")        # costas encostadas na parede oeste da cozinha (frente para o meio)
if _gel:
    bpy.context.view_layer.update(); pts = [_gel.matrix_world @ Vector(c) for c in _gel.bound_box]
    _cx, _cy = (min(p.x for p in pts) + max(p.x for p in pts)) / 2, (min(p.y for p in pts) + max(p.y for p in pts)) / 2
    _pr = max(p.y for p in pts) - min(p.y for p in pts)
    _gel.matrix_world = Matrix.Translation((KX0 + .1 + _pr / 2 + .01, _cy, 0)) @ Matrix.Rotation(-PI / 2, 4, "Z") @ Matrix.Translation((-_cx, -_cy, 0)) @ _gel.matrix_world
trocar_peca("cesto_lixo_sujo_realista.glb", [sorted([c for c in bpy.data.objects[n].children if c.type == "MESH"], key=lambda c: not c.name.endswith("_Corpo"))
                                        for n in ("Cesto_Sala", "Cesto_Direcao") if n in bpy.data.objects], escala=1.35)      # 51 cm no modelo -> ~70 cm, lixeira de 50 L
trocar_peca("cesto_lixo_azul_sujo_realista.glb", [sorted([c for c in bpy.data.objects["Corredor_Lixeira_Cheia"].children if c.type == "MESH"], key=lambda c: not c.name.endswith("_Corpo"))]
            if "Corredor_Lixeira_Cheia" in bpy.data.objects else [], escala=1.35)      # mesmo cesto, versao azul (canais R e B trocados na textura)
for o in _obs(r"^Corredor_Papel_Amassado"):           # papel de cima da tampa retirado a pedido do autor (o do chao fica)
    if o.matrix_world.translation.z > FZ + .3: bpy.data.objects.remove(o, do_unlink=True)
# folha amassada do autor (o GLB tem 9 x 12 cm; x2 = folha de caderno amassada) no lugar das bolinhas do chao das salas e do corredor
trocar_peca("papel_amassado_realista.glb", _cada(r"^Sala_\d+_Papel_Amassado_Chao(\.\d+)?$"), girar_acaso=True, escala=2)
trocar_peca("papel_amassado_realista.glb", _cada(r"^Corredor_Papel_Amassado(\.\d+)?$"), girar_acaso=True, escala=2)
# o papel do autor e quase chato (1 cm): fica 8 mm acima do piso de verdade (raio para baixo); colado no piso o site mostrava so as pontas (z-fighting)
_pp = _obs(r"^(Sala_\d+_Papel_Amassado_Chao|Corredor_Papel_Amassado)(\.\d+)?$")
bpy.context.view_layer.update()
_bzs = [min((o.matrix_world @ Vector(c)).z for c in o.bound_box) for o in _pp]
_cs = [o.matrix_world.translation.copy() for o in _pp]
for o in _pp: o.location.z += 1000
bpy.context.view_layer.update(); _dg = bpy.context.evaluated_depsgraph_get()
_dz = []
for o, _bz, _c in zip(_pp, _bzs, _cs):
    _ok, _hit, *_ = bpy.context.scene.ray_cast(_dg, Vector((_c.x, _c.y, _bz + .4)), Vector((0, 0, -1)), distance=1.0)
    _dz.append(_hit.z + .008 - _bz if _ok and abs(_hit.z - _bz) < .08 else 0)      # so o piso (nao a travessa de uma cadeira)
for o, d in zip(_pp, _dz): o.location.z += d - 1000
say("[AUTOR] papel amassado apoiado no piso: %d de %d (subiu %s cm)" % (sum(1 for d in _dz if d), len(_pp), ",".join("%.1f" % (d * 100) for d in _dz)))
def _murais():                                    # murais de cortica dos corredores (com moldura e desenhos presos)
    gs = []
    for a in _obs(r"^(Corredor_Frente|Corredor_Fundos|Pav1_Frente|Pav1_Fundos)_Mural(\.\d+)?$"):
        base = _re.sub(r"\.\d+$", "", a.name); ca = a.matrix_world.translation
        gs.append([a] + [o for o in bpy.data.objects if o.type == "MESH" and o.name.startswith(base + "_") and (o.matrix_world @ Vector(o.bound_box[0]) - ca).xy.length < 1.0])
    return gs
_ms = _murais()                                   # tres murais do autor alternados pelos corredores, para nao ficarem todos iguais
trocar_peca("mural_corredor_realista.glb", _ms[0::3], virar=lambda g: "Fundos" in g[0].name, rebake=True)
trocar_peca("mural_corredor_variacao_realista.glb", _ms[1::3], virar=lambda g: "Fundos" in g[0].name, rebake=True)
trocar_peca("mural_corredor_variacao_2_realista.glb", _ms[2::3], virar=lambda g: "Fundos" in g[0].name, rebake=True)
_hd = bpy.data.objects.get("Hidrante_Caixa")       # mural que caia atras da caixa do hidrante: sai (o hidrante fica na frente dele)
if _hd:
    bpy.context.view_layer.update(); _hp = [_hd.matrix_world @ Vector(c) for c in _hd.bound_box]
    def _vivo(o):
        try: return o.name in bpy.data.objects
        except ReferenceError: return False                 # trocar_peca ja apagou as pecas extras do grupo
    for g in _ms:
        g = [o for o in g if _vivo(o)]
        if not g: continue
        _mp = [g[0].matrix_world @ Vector(c) for c in g[0].bound_box]
        if (min(p.x for p in _mp) < max(p.x for p in _hp) + .05 and min(p.x for p in _hp) - .05 < max(p.x for p in _mp)
                and min(p.y for p in _mp) < max(p.y for p in _hp) + .3 and min(p.y for p in _hp) - .3 < max(p.y for p in _mp)
                and min(p.z for p in _mp) < max(p.z for p in _hp) and min(p.z for p in _hp) < max(p.z for p in _mp)):
            say("[AUTOR] mural %s atras do hidrante: retirado" % g[0].name)
            for o in g: bpy.data.objects.remove(o, do_unlink=True)
def _pes(rx, raio=.2):                                 # agrupa as pecas soltas de cada pe de planta pela posicao
    gs = []
    for o in _obs(rx):
        c = o.matrix_world.translation; g = next((g for g in gs if (g[0].matrix_world.translation - c).xy.length < raio), None)
        (g.append(o) if g else gs.append([o]))
    return gs
trocar_peca("mesa_professor_sujo_realista.glb", _dados("Peca_mesa_professor"))
trocar_peca("horta_alface_realista.glb", _pes(r"^Horta_Alface"), dec=.3, girar_acaso=True)
trocar_peca("horta_couve_realista.glb", [sorted(g, key=lambda o: not o.name.startswith("Horta_Couve_Talo")) for g in _pes(r"^Horta_Couve", .25)], dec=.6, girar_acaso=True)
def _quadros():                                    # quadros brancos das salas (placa + moldura); o aparador fica
    return [[q] + _obs(r"^%s_Moldura(\.\d+)?$" % _re.escape(q.name)) for q in _obs(r"^(.+_)?Quadro$")
            if q.data.materials and q.data.materials[0] == M["quadro_branco"]]
_qs = _quadros()                                   # variacao do autor (aula de matematica ja escrita) nas salas de QUADRO_ESCRITO
trocar_peca("quadro_branco_sujo_realista.glb", [g for g in _qs if not g[0].name.startswith(QUADRO_ESCRITO)])
trocar_peca("quadro_branco_variacao_sujo_realista.glb", [g for g in _qs if g[0].name.startswith(QUADRO_ESCRITO)])
trocar_peca("regador_sujo_realista.glb", [_obs(r"^Horta_Regador")])
trocar_peca("hidrante_sujo_realista.glb", [_obs(r"^Hidrante_(Caixa|Vidro|Texto)")])
trocar_peca("mural_avisos_realista.glb", [sorted([c for c in bpy.data.objects["Mural_Entrada"].children if c.type == "MESH"], key=lambda c: not c.name.startswith("Mural_Entrada_Quadro"))]
            if "Mural_Entrada" in bpy.data.objects else [])
trocar_peca("caixas_arquivo_sujo_realista.glb", [_obs(r"^Direcao_Armario_Caixa_Arquivo")])      # as duas caixas (azul e amarela) num modelo so
trocar_peca("mochila_chao_sujo_realista.glb", _cada(r"^.+_Mochila_Chao(\.\d+)?$"), dec=.12)      # 52 copias: malha leve
trocar_peca("extintor_sujo_realista.glb", [sorted(_obs(r"^%s_(Corpo|Valvula|Gatilho|Alca|Mangueira|Rotulo|Suporte|Placa|Placa_Texto)(\.\d+)?$" % e.name), key=lambda o: not o.name.endswith("_Corpo"))
                                      for e in sorted(bpy.data.objects, key=lambda o: o.name) if e.type == "EMPTY" and _re.match(r"^Extintor_[A-Za-z0-9]+(_[AB])?$", e.name)])      # placa do modelo recuada ate a parede em modelos/extintor_realista.glb (vinha 21 cm a frente)
bpy.context.view_layer.update()
for _en, (_x, _y, _du) in EXTINTORES.items():      # extintor novo (com a placa) encostado na parede: a placa ficava solta
    _a = bpy.data.objects.get(_en + "_Corpo")
    if not _a: continue
    _d = min((_a.matrix_world @ Vector(c)).x * _du[0] + (_a.matrix_world @ Vector(c)).y * _du[1] for c in _a.bound_box) - (_x * _du[0] + _y * _du[1])
    _a.matrix_world = Matrix.Translation((-_d * _du[0], -_d * _du[1], 0)) @ _a.matrix_world
for o in _obs(r"^.+_Quadro_Texto"): bpy.data.objects.remove(o, do_unlink=True)      # o quadro novo ja vem com a materia escrita
for _pn, (_sl, _vir) in PLACAS_PORTA.items():      # placas das portas: o texto do modelo olha para -y
    trocar_peca("placa_%s_realista.glb" % _sl, [_obs(r"^%s(_Texto)?$" % _pn)], giro={"+y": PI, "-x": -PI / 2}.get(_vir, 0))
trocar_peca("placa_horta_realista.glb", [_obs(r"^Horta_Placa")])
trocar_peca("horta_cebolinha_realista.glb", _pes(r"^Horta_Cebolinha", .1), girar_acaso=True)
trocar_peca("livro_ocorrencias_realista.glb", [_obs(r"^I_Livro_Ocorrencias_Capa")])
trocar_peca("pasta_frequencia_realista.glb", [_obs(r"^I_Pasta_Frequencia_Capa")])
trocar_peca("vaso_sanitario_sujo_realista.glb", _dados("Peca_vaso"))
_tampa = _malha_glb("tampa_vaso_sujo_realista.glb")       # tampa do autor, aberta e encostada atras (pivo da dobradica dado por ele)
if _tampa:
    _pv = Vector((0, .225, .432))
    _cz = Vector((0, 0, .436))                         # vira de face: lado liso para fora, apoios de borracha contra a parede
    _tampa.transform(Matrix.Translation(_cz) @ Matrix.Rotation(math.pi, 4, "Y") @ Matrix.Translation(-_cz))
    _cy = Vector((0, -.037, 0))                         # e gira no comprimento: ponta arredondada em cima, lado reto na dobradica (pedido do autor, 01/12)
    _tampa.transform(Matrix.Translation(_cy) @ Matrix.Rotation(math.pi, 4, "Z") @ Matrix.Translation(-_cy))
    _tampa.transform(Matrix.Translation(_pv) @ Matrix.Rotation(math.radians(-100), 4, "X") @ Matrix.Translation(-_pv))
    for _v in [o for o in bpy.data.objects if o.type == "MESH" and o.data.name.startswith("Autor_vaso_sanitario")]:
        _t = bpy.data.objects.new(_v.name + "_Tampa", _tampa); C_SOLTO.objects.link(_t); _t.matrix_world = _v.matrix_world.copy()
    say("[AUTOR] tampa do vaso aberta em %d vaso(s)" % sum(1 for o in bpy.data.objects if o.name.endswith("_Tampa") and o.data == _tampa))
_mac = _malha_glb("macaneta_porta_realista.glb")     # macaneta do autor nas portas azuis do corredor (mesma medida da antiga:
if _mac:                                              # centro do espelho em x=0, face da porta em y=0, saindo para +y, z absoluto)
    _mac_esp = _mac.copy(); _mac_esp.transform(Matrix.Scale(-1, 4, Vector((0, 1, 0)))); _mac_esp.flip_normals()
    for o in [o for o in bpy.data.objects if _re.match(r"^Porta_Fechada_(Espelho|Roseta|Macaneta|Chave)", o.name)]: bpy.data.objects.remove(o, do_unlink=True)
    for x, y, s_ in ((-14.95, YC0, 1), (12.95, YC0, 1), (-9.05, YC1, -1), (-2.05, YC1, -1), (16.45, YC1, -1)):
        _t = bpy.data.objects.new("Porta_Fechada_Macaneta_Autor", _mac if s_ == 1 else _mac_esp); C_SOLTO.objects.link(_t)
        _t.location = (x + .34, y + s_ * .027, 0)
        _t = bpy.data.objects.new("Porta_Fechada_Macaneta_Autor_Dentro", _mac_esp if s_ == 1 else _mac); C_SOLTO.objects.link(_t)   # lado de dentro da sala
        _t.location = (x + .34, y - s_ * .027, 0)
    say("[AUTOR] macaneta nas 5 portas do corredor (dos dois lados)")
    # portas amarelas das salas de cima: folha aberta encostada na parede (plano YZ), macaneta dos dois lados (sx);
    # modelo: sai para +y, alavanca para -x -> aqui sai para sx em x e a alavanca aponta para o meio da folha (-s_ em y)
    for o in [o for o in bpy.data.objects if _re.match(r"^Pav1_Porta_(Macaneta|Roseta)", o.name)]: bpy.data.objects.remove(o, do_unlink=True)
    _dz = (P1Z + 1.02) - (FZ + 1.05)                                   # altura da alavanca antiga no 1o andar
    for a, y, s_ in ((24.5, PC0, -1), (34.5, PC0, -1), (14.5, PC1, 1)):
        yf = y + s_ * (.13 + .45)
        for sx in (-1, 1):
            R = Matrix(((0, sx, 0, 0), (s_, 0, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1)))
            me = _mac.copy(); me.transform(Matrix.Translation((a + .03 + sx * .02, yf + s_ * .4, _dz)) @ R)
            if R.determinant() < 0: me.flip_normals()
            _t = bpy.data.objects.new("Pav1_Porta_Macaneta_Autor", me); C_SOLTO.objects.link(_t)
    say("[AUTOR] macaneta nas 3 portas amarelas abertas (dos dois lados)")
    # porta da cozinha (folha lisa no plano YZ em x = KX1, y KY0+1,0 .. 1,9): macaneta dos dois lados, alavanca para o meio
    for sx in (-1, 1):
        R = Matrix(((0, sx, 0, 0), (1, 0, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1)))
        me = _mac.copy(); me.transform(Matrix.Translation((KX1 + sx * .02, KY0 + 1.78, 0)) @ R)
        if R.determinant() < 0: me.flip_normals()
        _t = bpy.data.objects.new("Cozinha_Porta_Macaneta_Autor", me); C_SOLTO.objects.link(_t)
    # portas que abrem no site (banheiro, direcao, sala 104): macaneta filha da dobradica, para girar junto com a folha
    _n = 0
    for _p in [o for o in bpy.data.objects if o.type == "EMPTY" and o.name in ("I_Porta_Banheiro", "I_Porta_Direcao", "I_Porta_Sala")]:
        for o in [c for c in _p.children if _re.search(r"_Macaneta", c.name)]: bpy.data.objects.remove(o, do_unlink=True)
        _larg = .88
        for s_ in (1, -1):
            _t = bpy.data.objects.new(_p.name + "_Macaneta_Autor", _mac if s_ == 1 else _mac_esp); C_INT.objects.link(_t)
            _t.parent = _p; _t.location = (_larg - .08, s_ * .0225, 1.02 - (FZ + 1.05)); _n += 1
    say("[AUTOR] macaneta em %d lados de porta que abre (banheiro, direcao, sala)" % _n)
trocar_peca("valvula_descarga_sujo_realista.glb", _dados("Peca_valvula"))
trocar_peca("cuba_torneira_sujo_realista.glb", _dados("Peca_cuba_torneira"))
trocar_peca("papeleira_higienica_sujo_realista.glb", _cada(r"^Banheiro_Papeleira_Higienica(\.\d+)?$"))
trocar_peca("alcool_gel_sujo_realista.glb", [sorted(_obs(r"^Banheiro_Alcool_Gel"), key=lambda o: "Visor" in o.name)])      # caixa + visor azul
trocar_peca("mictorio_sujo_realista.glb", _dados("Peca_mictorio"))
for o in [o for o in bpy.data.objects if o.name.startswith("Banheiro_Mictorio")]:   # fora do lightmap: a luz assada na cuba funda fazia manchas com forma
    for c in list(o.users_collection): c.objects.unlink(o)
    C_SOLTO.objects.link(o)
def _material_estante():                           # blocos coloridos das estantes das salas -> modelos do autor, no tamanho real deles
    bpy.context.view_layer.update(); rx = random.Random(41)
    malhas = {k: _malha_glb(k + ("_sujo" if k != "pilha_livros" else "") + "_realista.glb") for k in ("pilha_livros", "caixa_arquivo", "caixa_organizadora")}
    if not all(malhas.values()): say("[AUTOR] material da estante: falta modelo"); return
    larg_m = {k: max(v.vertices[i].co.x for i in range(len(v.vertices))) - min(v.vertices[i].co.x for i in range(len(v.vertices))) for k, v in malhas.items()}
    vaos = {}                                      # (estante, prateleira, vao) -> [(x local, objeto, tipo, base local)]
    for a in _obs(r"^.+_Estante_Material(\.\d+)?$"):
        r = a.parent; inv = r.matrix_world.inverted(); d = _caixa_local(a)
        pts = [inv @ (a.matrix_world @ Vector(c)) for c in a.bound_box]
        bl = Vector(((min(p.x for p in pts) + max(p.x for p in pts)) / 2, (min(p.y for p in pts) + max(p.y for p in pts)) / 2, min(p.z for p in pts)))
        tipo = "pilha_livros" if d[2] < .2 and bl.z > .9 else "caixa_arquivo" if d[0] < .2 else "caixa_organizadora"
        vao = min(2, max(0, int((bl.x + 1.8) // 1.2)))      # estante de 3,6 m em 3 vaos de 1,2 m
        vaos.setdefault((r.name, round(bl.z, 1), vao), []).append((bl.x, a, tipo, bl))      # prateleiras em .075/.515/.995: round(,2) separava a mesma prateleira em dois grupos
    n = tira = 0
    for (rn, z, vao), its in vaos.items():         # arruma cada vao da esquerda para a direita, sem uma peca entrar na outra
        its.sort(key=lambda t: t[0]); x0, x1 = -1.8 + vao * 1.2 + .05, -1.8 + (vao + 1) * 1.2 - .05
        while its and sum(larg_m[t[2]] for t in its) + .04 * (len(its) - 1) > x1 - x0:
            bpy.data.objects.remove(its.pop()[1], do_unlink=True); tira += 1
        if not its: continue
        folga = (x1 - x0 - sum(larg_m[t[2]] for t in its)) / (len(its) + 1); x = x0
        for _, a, tipo, bl in its:
            x += folga + larg_m[tipo] / 2; r = a.parent
            rz = PI + rx.uniform(-.06, .06)        # frente do modelo (-y) para a sala (a frente da estante e +y local)
            mw = r.matrix_world @ Matrix.Translation((x, bl.y, bl.z)) @ Matrix.Rotation(rz, 4, "Z")
            a.modifiers.clear(); a.data = malhas[tipo]; a.matrix_world = mw; x += larg_m[tipo] / 2; n += 1
    say("[AUTOR] material da estante: %d bloco(s) trocado(s), %d sem espaco retirado(s)" % (n, tira))
_material_estante()
trocar_peca("papeleira_toalha_sujo_realista.glb", [_obs(r"^Banheiro_Papeleira_Toalha")])
trocar_peca("bancada_banheiro_sujo_realista.glb", [_obs(r"^Banheiro_Bancada")])      # tampo, rodabanca e saia; cubas e torneiras continuam as pecas proprias
trocar_peca("porta_corta_fogo_sujo_realista.glb", _cada(r"^Pav1_Porta_Corta_Fogo(\.\d+)?$"), virar=lambda g: g[0].matrix_world.translation.x > 25)      # as duas pontas do corredor de cima, frente para dentro
trocar_peca("contentor_lixo_sujo_realista.glb", [[c] + [o for o in _obs(r"^Contentor_Lixo_(Tampa|Roda)") if abs(o.matrix_world.translation.x - c.matrix_world.translation.x) < .35]
                                            for c in _obs(r"^Contentor_Lixo_Corpo")])      # corpo + tampa + 2 rodas de cada um dos 3 contentores
# recepcao como a referencia do autor (30/11): quadro de AVISOS de cortica com moldura de aluminio, longarina azul de 2 lugares
# e placa azul RECEPCAO (no lugar do mural grande e das 4 cadeiras de plastico da parede da entrada)
_qa, _lg = _malha_glb("quadro_avisos_recepcao_realista.glb"), _malha_glb("longarina_azul_realista.glb")
if _qa and _lg:
    for o in [o for o in bpy.data.objects if _re.match(r"^Recepcao_(Mural|Cadeira)(?!_Atendente)", o.name)]: bpy.data.objects.remove(o, do_unlink=True)
    box("Recepcao_Barra", (.012, 6.8, 1.4), (-9.894, 6.5, FZ + .7), M["barra_az"], C_TER)      # barra azul tambem nesta parede (face em x = -9,90)
    # tudo na parede atras do balcao (divisoria x = -10, face para +x), como a foto: avisos a esquerda de quem chega, placa
    # RECEPCAO no meio (embaixo do relogio), extintor com a marcacao de piso a direita (ja existia)
    _t = bpy.data.objects.new("Recepcao_Quadro_Avisos", _qa); C_SOLTO.objects.link(_t); _t.location = (-9.872, 4.3, FZ + 1.62); _t.rotation_euler = (0, 0, -PI / 2)   # frente +y -> +x
    _t = bpy.data.objects.new("Recepcao_Longarina", _lg); C_SOLTO.objects.link(_t); _t.location = (-9.59, 4.1, FZ); _t.rotation_euler = (0, 0, PI / 2)            # encosto (+y) -> parede (-x)
    _pr = _malha_glb("placa_recepcao_azul_realista.glb")
    if _pr:
        _t = bpy.data.objects.new("Recepcao_Placa_Azul", _pr); C_SOLTO.objects.link(_t)
        _t.location = (-9.869, 6.4, FZ + 1.52); _t.rotation_euler = (0, 0, PI / 2); _t.scale = (3.2, 3.2, 3.2)    # frente -y -> +x; 1,28 x 0,51 m como na foto
    # parede da recepcao que da para a direcao (x = -2, face em x = -2,10 virada para -x): barra azul, quadro de comunicados e
    # longarina de 3 lugares a esquerda da porta (y > 5,9), como a referencia do autor
    for y0, y1 in ((3.1, 5.0), (5.9, 9.9)): box("Recepcao_Barra", (.012, y1 - y0, 1.4), (-2.106, (y0 + y1) / 2, FZ + .7), M["barra_az"], C_TER)
    _qc, _l3 = _malha_glb("quadro_comunicados_realista.glb"), _malha_glb("longarina_3_lugares_realista.glb")
    if _qc:
        _t = bpy.data.objects.new("Recepcao_Quadro_Comunicados", _qc); C_SOLTO.objects.link(_t); _t.location = (-2.117, 7.6, FZ + 1.62); _t.rotation_euler = (0, 0, PI / 2)   # frente +y -> -x
    if _l3:
        _t = bpy.data.objects.new("Recepcao_Longarina_3", _l3); C_SOLTO.objects.link(_t); _t.location = (-2.41, 7.6, FZ); _t.rotation_euler = (0, 0, -PI / 2)        # encosto (+y) -> parede (+x)
    say("[AUTOR] recepcao: quadro de avisos e longarina azul")
_ca = _malha_glb("cadeira_atendimento_azul_realista.glb")     # direcao (visitas e diretora) e atendente da recepcao (no lugar das de plastico branco)
if _ca:
    _n = 0
    for o in [o for o in bpy.data.objects if o.name.startswith(("Direcao_Cadeira_Visita", "Direcao_Cadeira_Diretora", "Recepcao_Cadeira_Atendente")) and not o.name.endswith("_Autor")]:
        _t = bpy.data.objects.new(o.name.split(".")[0] + "_Autor", _ca); C_SOLTO.objects.link(_t)
        _t.location = (o.location.x, o.location.y, o.location.z); _t.rotation_euler = (0, 0, PI / 2 if o.name.startswith("Recepcao") else o.rotation_euler.z)   # olha para -y como a de plastico; a da atendente vira para o balcao (+x)
        bpy.data.objects.remove(o, do_unlink=True); _n += 1
    say("[AUTOR] cadeira de atendimento azul em %d lugar(es) (direcao e recepcao)" % _n)
# estante da direcao (x 5,35 .. 5,85, y 8,0 .. 9,2, frente para -x) com os materiais do autor, como a referencia dele (30/11).
# Vao livre das prateleiras: 1,60 e 1,26 -> 31 cm; as de baixo -> 21-24 cm (so caixa bege, pilha e caixa cinza reduzida).
# Pecas com a frente (etiquetas, lombadas) em -y: giro de -90 graus vira a frente para a sala (-x).
_n = 0
for arq, y, z, esc in (("livros_em_pe", 8.95, 1.60, 1), ("livros_em_pe", 8.66, 1.60, 1), ("ficharios", 8.98, 1.26, 1), ("ficharios", 8.75, 1.26, 1),
                       ("caixas_bege", 8.72, .99, 1), ("pilha_livros", 8.3, .74, 1), ("caixas_cinzas", 8.4, .24, .78)):
    _me = _malha_glb("estante_%s_realista.glb" % arq)
    if not _me: continue
    _prof = max(v.co.y for v in _me.vertices) - min(v.co.y for v in _me.vertices)
    _t = bpy.data.objects.new("Direcao_Estante_" + arq, _me); C_SOLTO.objects.link(_t)
    _t.location = (5.346 + .03 + _prof * esc / 2, y, z + .002); _t.rotation_euler = (0, 0, -PI / 2); _t.scale = (esc, esc, esc); _n += 1
say("[AUTOR] estante da direcao com %d grupos de material" % _n)
_aq = _malha_glb("arquivo_aco_cinza_realista.glb")         # arquivo de aco do autor: canto da parede do fundo da direcao (y = 10), a esquerda de quem entra
if _aq:
    _t = bpy.data.objects.new("Direcao_Arquivo_Aco", _aq); C_SOLTO.objects.link(_t); _t.location = (-1.45, 9.9 - .275 - .01, FZ)   # gavetas (-y) para a sala
_fs = _malha_glb("folhas_secas_realista.glb")                   # folhas secas do autor (plano de 7,24 m com recorte) embaixo dos jacarandas
for k, (x, y) in enumerate(((-24.0, -24.0), (24.0, -31.0))):
    ang = random.Random(k + 5).uniform(0, PI)
    if not _fs: adesivo_chao("Sujeira_Folhas_Secas_%d" % k, x + .3, y - .2, 5.5, 5.5, ang, M_FOLHAS, FZ, folga=.004); continue
    ok, loc, nor, ob = _raio_ate(Vector((x + 2.2, y - .2, FZ + .6)), Vector((0, 0, -1)), 1.2)        # piso fora do canteiro
    _t = bpy.data.objects.new("Sujeira_Folhas_Secas_%d" % k, _fs); C_SOLTO.objects.link(_t)
    _t.location = (x + .3, y - .2, (loc.z if ok else FZ) + .004); _t.rotation_euler = (0, 0, ang)
# bandeira do Estado do Rio ENROLADA no mastro do meio, parada (pedido do autor, 01/12): tecido azul e branco enrolado
# com dobras; o brasao nao aparece (fica dentro do rolo - e o projeto nao usa brasao oficial)
def tex_bandeira_rj(W=128, H=256):
    yy, xx = np.mgrid[0:H, 0:W]; u, v = xx / W, yy / H
    faixa = (np.floor(u * 4 + v * 1.6) % 2).astype(float)          # quartos azul/branco vistos torcidos no rolo
    sombra = .82 + .18 * np.abs(np.sin(u * PI * 10))                  # dobras
    rgb = np.zeros((H, W, 3)); azul = np.array((.06, .2, .52)); branco = np.array((.93, .93, .9))
    rgb[:] = azul * faixa[..., None] + branco * (1 - faixa[..., None]); rgb *= sombra[..., None]
    return rgb
def bandeira_enrolada(nome, x, y, ztop, L=1.35, nseg=16, nz=14):
    bm = bmesh.new(); uvl = bm.loops.layers.uv.new(); rings = []
    for j in range(nz + 1):
        t = j / nz; r0 = .052 + .055 * math.sin(t * PI) ** .7 * (1 - .4 * t)
        rings.append([bm.verts.new((x + r0 * (1 + .18 * math.sin(a * 5 + t * 9)) * math.cos(a), y + r0 * (1 + .18 * math.sin(a * 5 + t * 9)) * math.sin(a), ztop - t * L))
                      for a in [2 * PI * i / nseg for i in range(nseg)]])
    for j in range(nz):
        for i in range(nseg):
            i2 = (i + 1) % nseg
            f = bm.faces.new((rings[j + 1][i], rings[j + 1][i2], rings[j][i2], rings[j][i]))       # normal para fora
            for lp, c in zip(f.loops, ((i / nseg, 1 - (j + 1) / nz), ((i + 1) / nseg, 1 - (j + 1) / nz), ((i + 1) / nseg, 1 - j / nz), (i / nseg, 1 - j / nz))): lp[uvl].uv = c
    me = bpy.data.meshes.new(nome); bm.to_mesh(me); bm.free()
    for pl in me.polygons: pl.use_smooth = True
    me.materials.append(_mat_img("bandeira_rj_enrolada", tex_bandeira_rj()))
    ob = bpy.data.objects.new(nome, me); C_SOLTO.objects.link(ob); return ob
# bandeira_enrolada("Mastro_Bandeira_RJ", -8.2, -12.5, FZ + 8.9 - .18)      # retirada a pedido do autor (01/12): nao ficou boa

# ---- detalhes de realismo (pedido do autor, 01/12) ----
# 1) tomadas, interruptores amarelados e canaleta branca de fio aparente (salas, corredores, recepcao, direcao).
#    Cada peca acha a parede com um raio numa altura livre e encosta nela, virada para fora.
M.update({"interruptor": mat("Interruptor_Amarelado", "#e4dcc3", .45), "tecla": mat("Interruptor_Tecla", "#d6cdb2", .4),
          "canaleta": mat("Canaleta_PVC", "#ece8de", .5), "furo_tomada": mat("Tomada_Furo", "#3a3631", .6)})
_n_el = [0, 0]
_TOMADA = _malha_glb("tomada_realista.glb")
_INTERR = _malha_glb("interruptor_canaleta_realista.glb")
def _parede(origem, direcao, z_raio, dist=3.0):
    d = Vector((direcao[0], direcao[1], 0)).normalized()
    ok, loc, nor, ob = _raio_ate(Vector((origem[0], origem[1], z_raio)), d, dist)
    if not ok or abs(nor.z) > .2: _n_el[1] += 1; return None
    nor = Vector((nor.x, nor.y, 0)).normalized()
    if nor.dot(d) > 0: nor = -nor
    return Vector((loc.x, loc.y, 0)), nor, math.atan2(-nor.x, nor.y)
def _peca_parede(nome, p, z, tam, m, saliente=0.0):
    loc, nor, rz = p; c = loc + nor * (tam[1] / 2 + saliente) + Vector((0, 0, z))
    box(nome, tam, tuple(c), m, C_SOLTO, rot=(0, 0, rz), bevel=min(.004, tam[1] / 3))
def interruptor(nome, origem, direcao, zf, z_raio, z_teto):
    p = _parede(origem, direcao, z_raio)
    if not p: return
    if _INTERR:                                                     # modelo do autor: frente -y, fundo em y = +0,010, base (placa) a 1,14 m, canaleta ate o teto
        loc, nor, rz = p; t_ = bpy.data.objects.new(nome, _INTERR); C_SOLTO.objects.link(t_)
        t_.location = (loc.x + nor.x * .010, loc.y + nor.y * .010, zf + 1.14); t_.rotation_euler = (0, 0, math.atan2(nor.x, -nor.y)); _n_el[0] += 1; return
    _peca_parede(nome, p, zf + 1.2, (.08, .012, .12), M["interruptor"]); _peca_parede(nome + "_Tecla", p, zf + 1.2, (.03, .008, .055), M["tecla"], .012)
    _peca_parede(nome + "_Canaleta", p, (zf + 1.27 + z_teto) / 2, (.035, .018, z_teto - zf - 1.27), M["canaleta"]); _n_el[0] += 1
def tomada(nome, origem, direcao, zf, z_raio, z=.3):
    p = _parede(origem, direcao, z_raio)
    if not p: return
    if _TOMADA:                                                     # modelo do autor: frente para -x, fundo (parede) em x = +0,010, base z = 0
        loc, nor, rz = p; t_ = bpy.data.objects.new(nome, _TOMADA); C_SOLTO.objects.link(t_)
        t_.location = (loc.x + nor.x * .010, loc.y + nor.y * .010, zf + z - .04); t_.rotation_euler = (0, 0, math.atan2(-nor.y, -nor.x)); _n_el[0] += 1; return
    _peca_parede(nome, p, zf + z, (.08, .012, .08), M["interruptor"]); _peca_parede(nome + "_Furo", p, zf + z, (.03, .004, .03), M["furo_tomada"], .012); _n_el[0] += 1
for nome, x0, x1, y0, y1, a, b, yp, s_ in (("Sala_201", 10.0, 20.0, .5, PC0, 14.5, 15.4, PC0, -1), ("Sala_202", 20.0, 30.0, .5, PC0, 24.5, 25.4, PC0, -1),
                                           ("Sala_203", 30.0, 40.0, .5, PC0, 34.5, 35.4, PC0, -1), ("Sala_204", 10.0, 20.0, PC1, PROF - .5, 14.5, 15.4, PC1, 1)):
    zt = P1Z + PD1 - .05; yc = QUADRO_Y.get(nome, (y0 + y1) / 2)
    interruptor(nome + "_Interruptor", (b + .28, yp + s_ * 1.2), (0, -s_), P1Z, P1Z + 1.3, zt)        # ao lado da porta, por dentro
    for yy in (y0 + 2.0, y1 - 2.0): tomada(nome + "_Tomada", (x1 - 1.0, yy), (1, 0), P1Z, P1Z + 1.3)   # parede do fundo
    tomada(nome + "_Tomada", (x0 + 1.0, yc + 2.6), (-1, 0), P1Z, P1Z + .5)                             # junto da mesa do professor
for x, yo, dy in ((-11.5, 11.5, -1), (-3.0, 11.5, -1), (9.5, 11.5, -1), (-5.5, 11.5, 1), (4.0, 11.5, 1), (12.0, 11.5, 1)):
    tomada("Corredor_Tomada", (x, yo), (0, dy), FZ, FZ + .6, .35)
for x in (12.0, 22.0, 32.0): tomada("Pav1_Corredor_Tomada", (x, (PC0 + PC1) / 2), (0, -1), P1Z, P1Z + .6, .35)
interruptor("Recepcao_Interruptor", (-3.0, 4.55), (1, 0), FZ, FZ + 1.3, FZ + PD - .05)                 # junto da porta da direcao
tomada("Recepcao_Tomada", (-9.3, 7.5), (-1, 0), FZ, FZ + .6)                                           # atras do balcao
interruptor("Direcao_Interruptor", (-1.0, 6.2), (-1, 0), FZ, FZ + 1.3, FZ + PD - .05)                  # por dentro da direcao
say("[DETALHE] tomadas e interruptores: %d colocados, %d pulados" % tuple(_n_el))
# 2) direcao como a referencia: impressora e vaso de planta em cima do arquivo de aco; ventilador de teto
M.update({"impressora": mat("Impressora_Cinza_Claro", "#d8d9da", .4), "impressora_esc": mat("Impressora_Cinza_Escuro", "#55585c", .45)})
_zi = FZ + .72
_imp = _malha_glb("impressora_realista.glb")                    # impressora do autor (mesmas medidas da provisoria)
if _imp: _t = bpy.data.objects.new("Direcao_Impressora", _imp); C_SOLTO.objects.link(_t); _t.location = (-1.52, 9.51, _zi)
else:
    box("Direcao_Impressora", (.30, .32, .15), (-1.52, 9.6, _zi + .075), M["impressora"], C_SOLTO, bevel=.012)
    box("Direcao_Impressora_Tampa", (.28, .2, .02), (-1.52, 9.64, _zi + .16), M["impressora_esc"], C_SOLTO, bevel=.005)
    box("Direcao_Impressora_Bandeja", (.22, .1, .012), (-1.52, 9.40, _zi + .05), M["impressora_esc"], C_SOLTO)
    box("Direcao_Impressora_Papel", (.2, .09, .004), (-1.52, 9.40, _zi + .059), M["papel"], C_SOLTO)
# (vaso de planta em cima do arquivo retirado a pedido do autor, 01/12)
# (ventilador de teto: a direcao ja tinha um, Direcao_Ventilador)
# 3) mochilas e casacos pendurados no encosto de algumas cadeiras (o encosto fica 0,69 m atras do centro da carteira, em +x)
M.update({"casaco_%d" % i: mat("Casaco_%d" % i, c, .9) for i, c in enumerate(("#2c3440", "#8a8d91", "#9b2a2a", "#3d5a80", "#1f1f22"))})
_rm = random.Random(2012); _n_pend = 0
for nome, x0, x1, y0, y1 in (("Sala_201", 10.0, 20.0, .5, PC0), ("Sala_202", 20.0, 30.0, .5, PC0), ("Sala_203", 30.0, 40.0, .5, PC0), ("Sala_204", 10.0, 20.0, PC1, PROF - .5)):
    cs = [o for o in bpy.data.objects if o.name.startswith(nome + "_Carteira") and o.type in ("MESH", "EMPTY") and o.parent is None]
    for c in _rm.sample(cs, min(len(cs), 6)):
        rz = c.rotation_euler.z
        if c.type != "MESH": continue
        vw = [c.matrix_world @ v.co for v in c.data.vertices]
        topo = [v for v in vw if v.z > P1Z + .76]                                     # alto do encosto (acima do tampo da mesa)
        if not topo: continue
        cen = sum(vw, Vector()) / len(vw); e_ = sum(topo, Vector()) / len(topo)
        ex, ey = e_.x, e_.y; dv_ = Vector((e_.x - cen.x, e_.y - cen.y, 0)).normalized()   # do centro da carteira para o encosto = para tras
        fx, fy_ = dv_.x, dv_.y
        if _rm.random() < .5:                                                            # mochila pendurada atras do encosto
            box(nome + "_Mochila_Encosto", (.3, .14, .34), (ex + fx * .1, ey + fy_ * .1, P1Z + .62), M["moc_%d" % _rm.randrange(6)], C_SOLTO, rot=(0, 0, rz + _rm.uniform(-.15, .15)), bevel=.04)
            box(nome + "_Mochila_Alca", (.2, .02, .06), (ex + fx * .03, ey + fy_ * .03, P1Z + .82), M["moc_%d" % _rm.randrange(6)], C_SOLTO, rot=(0, 0, rz), bevel=.008)
        else:                                                                            # casaco jogado sobre o encosto
            m_ = M["casaco_%d" % _rm.randrange(5)]
            box(nome + "_Casaco", (.42, .1, .05), (ex, ey, P1Z + .85), m_, C_SOLTO, rot=(0, 0, rz), bevel=.02)
            box(nome + "_Casaco", (.4, .025, .34), (ex + fx * .05, ey + fy_ * .05, P1Z + .68), m_, C_SOLTO, rot=(.06, 0, rz), bevel=.01)
            box(nome + "_Casaco", (.38, .02, .16), (ex - fx * .04, ey - fy_ * .04, P1Z + .77), m_, C_SOLTO, rot=(-.05, 0, rz), bevel=.008)
        _n_pend += 1
say("[DETALHE] mochilas/casacos nos encostos: %d" % _n_pend)
# 4) folhas A4 coladas com fita nos trechos livres dos corredores: meio tortas, com um canto de baixo descolando da parede
def tex_aviso_a4(seed, W=126, H=178):
    r = np.random.default_rng(seed); a = np.ones((H, W, 3)) * np.array((.96, .95, .91))
    cor = np.array([(.15, .32, .62), (.72, .16, .14), (.1, .45, .25), (.85, .6, .1)][seed % 4])
    a[10:30, 10:W - 10] = cor                                                        # titulo em faixa colorida
    for k in range(r.integers(9, 14)):                                               # linhas de texto
        y = 42 + k * 9; a[y:y + 3, 12:r.integers(55, W - 12)] = (.35, .35, .36)
    a *= (.96 + .04 * r.random((H, W)))[..., None]
    return np.clip(a, 0, 1)
M_AVISOS = [_mat_img("aviso_a4_%d" % k, tex_aviso_a4(k)) for k in range(4)]
M.update({"fita": mat("Fita_Adesiva", "#e9dfb8", .35, alpha=.7)})
_ra = random.Random(112); _n_cart = 0
_FOLHA = _malha_glb("folha_colada_realista.glb")
if _FOLHA:                                                          # modelo do autor (frente +y): centraliza em x/z e encosta o fundo em y = 0
    vs_ = [v.co for v in _FOLHA.vertices]; mn_ = Vector([min(v[i] for v in vs_) for i in range(3)]); mx_ = Vector([max(v[i] for v in vs_) for i in range(3)])
    _FOLHA.transform(Matrix.Translation((-(mn_.x + mx_.x) / 2, -mn_.y, -(mn_.z + mx_.z) / 2)))
    _FOLHA.transform(Matrix.Scale(-1, 4, Vector((1, 0, 0)))); _FOLHA.flip_normals()          # texto aparecia espelhado (pedido do autor, 01/12)
def folha_colada(nome, x, y_parede, vir, zc, m, w=.21, h=.297):
    global _n_cart
    if _FOLHA:
        s_ = 1 if vir == "+y" else -1; t_ = bpy.data.objects.new(nome, _FOLHA); C_SOLTO.objects.link(t_)
        t_.location = (x, y_parede + s_ * .1 + s_ * .004, zc); t_.rotation_euler = (0, _ra.uniform(-.06, .06), 0 if s_ == 1 else PI); _n_cart += 1; return
    s_ = 1 if vir == "+y" else -1; nrm = Vector((0, s_, 0)); du = Vector(DIR_U[vir]); dv = Vector((0, 0, 1))
    ang = _ra.uniform(-.09, .09); ca, sa = math.cos(ang), math.sin(ang); U = du * ca + dv * sa; V = -du * sa + dv * ca
    c = Vector((x, y_parede + s_ * .1 + s_ * .006, zc)); canto = _ra.choice((0, 1))      # canto de baixo que descola (esq. ou dir.)
    def pt(u, v):
        k = max(0., (u - .7) / .3 if canto else (.3 - u) / .3) * max(0., (.3 - v) / .3)
        return c + U * (u - .5) * w + V * (v - .5) * h + nrm * (.035 * k * k)
    adesivo(nome, pt, 4, 4, C_SOLTO, mat_=m)
    for su in (-1, 1):                                                                  # dois pedacos de fita nos cantos de cima
        p_ = c + U * su * (w / 2 - .01) + V * (h / 2 - .01) + nrm * .002
        box(nome + "_Fita", (.06, .002, .02), tuple(p_), M["fita"], C_SOLTO, rot=(0, -su * .7 + ang, math.atan2(-nrm.x, nrm.y)))
    _n_cart += 1
def _so_parede(x, yp, vir, zc, w=.21, h=.297):   # a folha inteira tem que ficar sobre reboco liso (nao em porta, batente ou vao)
    bpy.context.view_layer.update(); dg_ = bpy.context.evaluated_depsgraph_get(); s_ = 1 if vir == "+y" else -1
    for dx_ in (-w / 2 - .03, 0, w / 2 + .03):
        for dz_ in (-h / 2, h / 2):
            ok_, loc_, _n, _i, ob_, _m = scene.ray_cast(dg_, Vector((x + dx_, yp + s_ * .4, zc + dz_)), Vector((0, -s_, 0)), distance=.45)
            if not ok_ or abs(loc_.y - (yp + s_ * .1)) > .02 or not ob_.material_slots or not ob_.material_slots[0].material: return False
            if ob_.material_slots[0].material.name not in ("Reboco_Interno", "Fachada_Branca") and not any(k_ in ob_.name for k_ in ("Sujeira", "Img_", "Umidade", "Infiltracao", "Mancha", "Fissura", "Desgaste", "Aviso_Colado")): return False
    return True
for x, yp, vir, zf in ((16.0, YC0, "+y", FZ), (18.2, YC0, "+y", FZ), (-3.02, YC1, "-y", FZ), (23.92, PC0, "+y", P1Z)):      # longe das placas de extintor (-3,5 e 22,0), que ficavam por cima das folhas
    z1_ = zf + 1.78 + _ra.uniform(-.05, .05)
    if not _so_parede(x, yp, vir, z1_): say("[DETALHE] folha em x=%.2f pulada: nao e parede lisa" % x); continue
    folha_colada("Corredor_Aviso_Colado", x, yp, vir, z1_, M_AVISOS[_n_cart % 4])          # acima da barra azul (1,40 m)
    if _ra.random() < .6 and x not in (-3.02, 23.92):   # ao lado da Sala de Leitura e no 1o andar so uma folha, perto da porta (pedido do autor, 04/12)
        z2_ = zf + 1.75 + _ra.uniform(-.06, .06)
        for x2_ in sorted((x - .32, x + .32), key=lambda _: _ra.random()):   # segunda folha do lado que for parede (nunca sobre a porta)
            if _so_parede(x2_, yp, vir, z2_): folha_colada("Corredor_Aviso_Colado", x2_, yp, vir, z2_, M_AVISOS[(_n_cart + 1) % 4]); break
say("[DETALHE] folhas coladas com fita nos corredores: %d" % _n_cart)
# 5) refeitorio, cozinha, cafe na recepcao, bebedouros e lixo miudo no patio (pedido do autor, 01/12)
M.update({"bandeja": mat("Bandeja_Plastico_Bege", "#d9c9a3", .45), "bandeja_l": mat("Bandeja_Plastico_Laranja", "#d9792f", .45),
          "copo_pl": mat("Copo_Plastico", "#eef0f2", .3, alpha=.75), "galao": mat("Galao_Agua_Azul", "#2f6fb5", .15, alpha=.8),
          "galao_tampa": mat("Galao_Tampa", "#1d4f91", .4), "pano": mat("Pano_De_Prato", "#e9e4d8", .9), "pano_faixa": mat("Pano_Faixa", "#b23a33", .9),
          "termica": mat("Garrafa_Termica", "#7d2027", .45, .15), "termica_tampa": mat("Garrafa_Termica_Tampa", "#e8e6e1", .3),
          "bala": mat("Papel_Bala", "#e9b630", .4), "embalagem": mat("Embalagem_Salgadinho", "#c9372c", .35, .3)})
_rr = random.Random(301)
_BAND_C = Vector()
def _bandeja_unica():
    """A bandeja do autor vem numa pilha de 12: fica so a de baixo (a parte solta mais baixa), centralizada."""
    me = _malha_glb("bandeja_pilha_sujo_realista.glb")                         # sem simplificar a malha (pedido do autor)
    if not me: return None
    bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table(); vistos = set(); ilhas = []
    for v in bm.verts:
        if v.index in vistos: continue
        pilha, ilha = [v], []
        vistos.add(v.index)
        while pilha:
            a_ = pilha.pop(); ilha.append(a_)
            for e in a_.link_edges:
                o_ = e.other_vert(a_)
                if o_.index not in vistos: vistos.add(o_.index); pilha.append(o_)
        ilhas.append(ilha)
    z0 = min(v.co.z for v in bm.verts)                                         # todos os pedacos que comecam no fundo da pilha = a bandeja de baixo
    manter = set(v.index for il in ilhas if min(v.co.z for v in il) < z0 + .008 for v in il)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.index not in manter], context="VERTS")
    c = sum((v.co for v in bm.verts), Vector()) / len(bm.verts); zmin = min(v.co.z for v in bm.verts)
    global _BAND_C
    _BAND_C = Vector(((min(v.co.x for v in bm.verts) + max(v.co.x for v in bm.verts)) / 2 - c.x, (min(v.co.y for v in bm.verts) + max(v.co.y for v in bm.verts)) / 2 - c.y, 0))
    bmesh.ops.translate(bm, verts=bm.verts[:], vec=(-c.x, -c.y, -zmin))
    bm.to_mesh(me); bm.free(); return me
_BANDEJA = _bandeja_unica()
_n_band = [0]
def bandeja_mesa(nome, x, y, z, rz, m):
    """No maximo 12 bandejas (as da antiga pilha do chao): nao aumenta a contagem de poligonos. Devolve False se ja acabaram."""
    if _n_band[0] >= 12: return False
    _n_band[0] += 1
    if _BANDEJA:
        t_ = bpy.data.objects.new(nome, _BANDEJA); C_SOLTO.objects.link(t_); t_.location = (x, y, z); t_.rotation_euler = (0, 0, rz); return True
    box(nome, (.45, .32, .02), (x, y, z + .01), m, C_SOLTO, rot=(0, 0, rz), bevel=.008); return True
def copo(nome, x, y, z, caido=False):
    if caido: cyl(nome, .03, .036, .09, (x, y, z + .033), M["copo_pl"], C_SOLTO, rot=(PI / 2, 0, _rr.uniform(0, PI)), seg=10)
    else: cyl(nome, .03, .036, .09, (x, y, z + .045), M["copo_pl"], C_SOLTO, seg=10)
# refeitorio: em 6 das 16 mesas, bandejas (algumas com copo) e copos soltos
_mesas = [(x, y) for x in (-42.5, -37.5, -32.5, -27.5) for y in (2.4, 5.0, 7.6, 10.2)]
for x, y in _rr.sample(_mesas, 6):
    zt = FZ + .757
    for j in range(_rr.randint(1, 3)):
        bx, by = x + _rr.uniform(-1.2, 1.2), y + _rr.choice((-.18, .18))
        if _rr.random() < .6: copo("Refeitorio_Copo", bx + _rr.uniform(-.12, .12), by + _rr.uniform(-.08, .08), zt)    # (as bandejas vao para as mesas com prato)
    if _rr.random() < .5: copo("Refeitorio_Copo", x + _rr.uniform(-1.3, 1.3), y + _rr.uniform(-.25, .25), zt, caido=True)
# cozinha: pano de prato pendurado na frente da bancada e dois galoes de 20 L no canto
box("Cozinha_Pano_Prato", (.3, .012, .42), (-40.6, KY1 - .87, FZ + .72), M["pano"], C_SOLTO, bevel=.004)
for dz in (.62, .66): box("Cozinha_Pano_Faixa", (.302, .014, .015), (-40.6, KY1 - .87, FZ + dz), M["pano_faixa"], C_SOLTO)
for k, (x, y) in enumerate(((-46.55, KY0 + .45), (-46.2, KY0 + .4))):
    cyl("Cozinha_Galao", .135, .135, .44, (x, y, FZ + .22), M["galao"], C_SOLTO, seg=16)
    cyl("Cozinha_Galao_Gargalo", .03, .045, .06, (x, y, FZ + .47), M["galao"], C_SOLTO, seg=10)
    cyl("Cozinha_Galao_Tampa", .035, .035, .025, (x, y, FZ + .51), M["galao_tampa"], C_SOLTO, seg=10)
# cafe na recepcao (a sala dos professores e fechada): garrafa termica e copinhos na ponta do balcao
_zb = FZ + 1.09
cyl("Recepcao_Garrafa_Termica", .055, .055, .26, (-8.62, 7.66, _zb + .13), M["termica"], C_SOLTO, seg=16)
cyl("Recepcao_Garrafa_Termica_Tampa", .045, .05, .05, (-8.62, 7.66, _zb + .285), M["termica_tampa"], C_SOLTO, seg=16)
for k in range(4): cyl("Recepcao_Copinho_Cafe", .022, .025, .05 + .012 * k, (-8.44, 7.53, _zb + (.05 + .012 * k) / 2), M["copo_pl"], C_SOLTO, seg=10)   # pilha
copo("Recepcao_Copinho_Usado", -8.74, 7.5, _zb)
# bebedouros: copinhos na borda e um caido no chao, e poca d'agua na frente (piso molhado brilha)
def tex_poca(S=128):
    yy, xx = (np.mgrid[0:S, 0:S] - S / 2) / (S / 2); ang = np.arctan2(yy, xx)
    d = np.hypot(xx * 1.2, yy) * (1 + .15 * np.sin(ang * 3 + 1) + .1 * (_ruido(S, S, 10, 7) - .5))
    rgba = np.zeros((S, S, 4)); rgba[..., 0], rgba[..., 1], rgba[..., 2] = .12, .13, .14; rgba[..., 3] = .28 * np.clip((.75 - d) / .15, 0, 1)
    return rgba
M_POCA = _mat_img("poca_agua_alpha", tex_poca(), True); M_POCA.node_tree.nodes.get("Principled BSDF").inputs["Roughness"].default_value = .05
for nome, x, y in (("Bebedouro", -2.5, BY0 - .35), ("Bebedouro_Patio", 15.0, -.75)):
    # (copinhos em cima do bebedouro retirados a pedido do autor, 01/12)
    # (copo caido no chao retirado a pedido do autor, 01/12)
    adesivo_chao(nome + "_Poca", x + .1, y - .45, .7, .45, _rr.uniform(-.3, .3), M_POCA, FZ, folga=.003)
# lixo miudo no patio: papel de bala e embalagem perto dos bancos e do caminho do portao (pouco e espalhado)
_n_lixo = 0
for x, y in ((-14, -7), (-20, -7), (14, -7), (28, -7), (-12, -22), (14, -22), (2.5, -30), (2.5, -20), (4.0, -12)):
    for j in range(_rr.randint(1, 2)):
        lx, ly = x + _rr.uniform(-1.2, 1.2), y + _rr.uniform(-1.0, 1.0)
        ok, loc, nor, ob = _raio_ate(Vector((lx, ly, FZ + .6)), Vector((0, 0, -1)), 1.2)
        if not ok or abs(loc.z - FZ) > .1: continue
        continue                                                         # (lixo no chao do patio retirado a pedido do autor, 01/12)
        _n_lixo += 1
say("[DETALHE] refeitorio, cozinha, cafe, bebedouros e %d lixinhos no patio" % _n_lixo)
# 6) cozinha com mais vida (pedido do autor, 01/12): mesa de preparo no centro, utensilios pendurados, mantimentos, limpeza
M.update({"tabua": mat("Tabua_Corte", "#c9a36b", .7), "cebola": mat("Cebola", "#b4783f", .6), "saco_arroz": mat("Saco_Arroz", "#efeadb", .85),
          "saco_feijao": mat("Saco_Feijao", "#d8c7a0", .85), "faixa_az": mat("Saco_Faixa_Azul", "#2a55a0", .6), "faixa_vm": mat("Saco_Faixa_Vermelha", "#b8322b", .6),
          "oleo": mat("Garrafa_Oleo", "#e2b23a", .1, alpha=.85), "balde": mat("Balde_Azul", "#2f6db5", .5), "lixeira_inox": mat("Lixeira_Inox", "#a9adb1", .3, .7),
          "prato_pl": mat("Prato_Plastico", "#e8e2d3", .4)})
MX, MY, MZ = -42.5, 17.2, FZ + .9
box("Cozinha_Mesa_Preparo", (2.0, .8, .04), (MX, MY, MZ - .02), M["inox"], C_MOV, bevel=.006)
box("Cozinha_Mesa_Preparo_Prateleira", (1.9, .7, .02), (MX, MY, FZ + .2), M["inox"], C_MOV)
for sx in (-1, 1):
    for sy in (-1, 1): cyl("Cozinha_Mesa_Preparo_Pe", .02, .02, .88, (MX + sx * .95, MY + sy * .35, FZ + .44), M["inox"], C_MOV, seg=8)
torno("Cozinha_Bacia", [(0, 0), (.14, 0), (.22, .11), (.235, .12), (.23, .125)], M["panela"], C_SOLTO, pos=(MX - .6, MY, MZ), seg=20)
box("Cozinha_Tabua", (.45, .3, .025), (MX + .05, MY + .05, MZ + .013), M["tabua"], C_SOLTO, rot=(0, 0, .15), bevel=.006)
for k in range(5): esfera("Cozinha_Cebola", .035, (MX + .25 + (k % 3) * .07, MY - .15 + (k // 3) * .07, MZ + .035), M["cebola"], C_SOLTO, sub=1)
torno("Cozinha_Escorredor_Arroz", [(0, 0), (.1, 0), (.16, .1), (.17, .105)], M["metal"], C_SOLTO, pos=(MX + .65, MY + .1, MZ), seg=16)
for k in range(8): cyl("Cozinha_Pratos", .11, .1, .012, (MX + .65, MY - .22, MZ + .006 + k * .013), M["prato_pl"], C_SOLTO, seg=20)
for k in range(3): box("Cozinha_Saco_Arroz", (.42, .28, .13), (MX - .3 + k * .02, MY, FZ + .27 + k * .13), M[("saco_arroz", "saco_feijao")[k % 2]], C_SOLTO, rot=(0, 0, k * .08), bevel=.03)
# utensilios pendurados na parede do fundo, a esquerda do fogao
box("Cozinha_Barra_Utensilios", (.8, .02, .02), (-45.4, KY1 - .12, FZ + 1.7), M["metal_cromo"], C_SOLTO)
for k in range(5):
    x = -45.7 + k * .15; L = .32 + (k % 2) * .06
    cyl("Cozinha_Concha_Cabo", .007, .007, L, (x, KY1 - .13, FZ + 1.7 - L / 2), M["metal"], C_SOLTO, seg=6)
    torno("Cozinha_Concha", [(0, 0), (.045 if k % 2 else .06, .0), (.05 if k % 2 else .065, .03)], M["metal"], C_SOLTO, pos=(x, KY1 - .15, FZ + 1.7 - L - .03), seg=12)
# mantimentos empilhados no chao junto da parede oeste (fardos de arroz e feijao)
_rk = random.Random(77)
for k in range(9):
    col_, lin_ = k % 3, k // 3
    box("Cozinha_Fardo", (.55, .38, .16), (-46.6, 19.3 + col_ * .42, FZ + .08 + lin_ * .16), M[("saco_arroz", "saco_feijao")[(k + lin_) % 2]], C_SOLTO, rot=(0, 0, PI / 2 + _rk.uniform(-.08, .08)), bevel=.035)
    box("Cozinha_Fardo_Faixa", (.56, .385, .03), (-46.6, 19.3 + col_ * .42, FZ + .1 + lin_ * .16), M[("faixa_az", "faixa_vm")[(k + lin_) % 2]], C_SOLTO, rot=(0, 0, PI / 2 + _rk.uniform(-.05, .05)))
# bancada: garrafas de oleo e escorredor de pratos ao lado da pia
for k in range(3): cyl("Cozinha_Oleo", .035, .035, .24, (-40.9 + k * .09, KY1 - .22, FZ + .9 + .12), M["oleo"], C_SOLTO, seg=12)
box("Cozinha_Escorredor_Pratos", (.45, .3, .03), (-37.95, KY1 - .5, FZ + .915), M["metal_cromo"], C_SOLTO)
for k in range(7): cyl("Cozinha_Escorredor_Prato", .1, .1, .01, (-38.1 + k * .045, KY1 - .5, FZ + 1.02), M["prato_pl"], C_SOLTO, rot=(0, PI / 2 - .15, 0), seg=16)
# limpeza: lixeira de pedal perto da bancada; balde e rodo no canto
cyl("Cozinha_Lixeira_Pedal", .17, .15, .5, (-37.45, 19.9, FZ + .25), M["lixeira_inox"], C_SOLTO, seg=18)
torno("Cozinha_Balde", [(0, 0), (.12, 0), (.15, .28), (.155, .28)], M["balde"], C_SOLTO, pos=(-37.35, 21.1, FZ), seg=16)
barra("Cozinha_Rodo_Cabo", (-37.2, 21.3, FZ + .02), (-37.15, 21.38, FZ + 1.3), .012, M["madeira"] if "madeira" in M else M["metal"], C_SOLTO, seg=6)
box("Cozinha_Rodo", (.4, .03, .06), (-37.2, 21.28, FZ + .04), M["preto"], C_SOLTO)
say("[DETALHE] cozinha com mesa de preparo, utensilios, mantimentos e limpeza")
# 7) refeitorio com mais vida (pedido do autor, 01/12): comida nas cubas do balcao termico, pratos servidos nas mesas,
#    jarras de suco e mochilas largadas nos bancos
M.update({"arroz": mat("Comida_Arroz", "#efe6cf", .7), "feijao": mat("Comida_Feijao", "#4a2c1d", .5), "macarrao": mat("Comida_Macarrao", "#e9c46a", .6),
          "frango": mat("Comida_Frango", "#b8743a", .6), "salada": mat("Comida_Salada", "#5d9b3a", .7), "farofa": mat("Comida_Farofa", "#d3a861", .9),
          "suco": mat("Jarra_Suco_Laranja", "#f08a24", .15, alpha=.85), "tomate": mat("Comida_Tomate", "#c8312a", .4), "colher": mat("Talher_Inox", "#c4c7ca", .25, .8)})
for k, cm in enumerate(("arroz", "feijao", "macarrao", "frango", "salada", "farofa")):
    x = -44.9 + k * 1.15
    box("Refeitorio_Comida", (.96, .46, .03), (x, KY0 - .45, FZ + .89), M[cm], C_SOLTO, bevel=.012)
    barra("Refeitorio_Concha", (x + .3, KY0 - .5, FZ + .9), (x + .42, KY0 - .7, FZ + 1.02), .008, M["metal"], C_SOLTO, seg=6)
_rf = random.Random(4242); _n_pr = 0
_PRATO_DV = None                                                    # (prato retirado: a comida vai direto nas divisoes da bandeja)
_COMIDA = {k: _malha_glb("comida_%s_realista.glb" % k) for k in ("arroz", "feijao", "bife", "batatas")}   # comida da Violencia Domestica
_SALADA = _malha_glb("salada_bandeja_realista.glb", dec=.25)            # salada do autor (7,7 mil tri -> ~1,9 mil)
# divisoes da bandeja do autor (centro da caixa da bandeja; fundo a 4 mm): (peca, dx, dy, escala x, escala y, giro)
_DIVISOES = (("arroz", -.055, .079, 1.75, 1.1, 0), ("feijao", .121, .079, 1.4, 1.4, 0), ("bife", -.104, -.074, .85, .85, PI / 2),
             ("batatas", .014, -.074, .95, .95, 0))
def comida_na_bandeja(nome, x, y, z, rz):
    ca, sa = math.cos(rz), math.sin(rz)
    def pos(dx, dy):
        lx, ly = _BAND_C.x + dx, _BAND_C.y + dy; return (x + ca * lx - sa * ly, y + sa * lx + ca * ly, z + .004)
    for k, dx, dy, ex, ey, g in _DIVISOES:
        if not _COMIDA.get(k): continue
        t_ = bpy.data.objects.new(nome + "_" + k, _COMIDA[k]); C_SOLTO.objects.link(t_); t_.location = pos(dx, dy); t_.rotation_euler = (0, 0, rz + g); t_.scale = (ex, ey, 1)
    if _SALADA:
        t_ = bpy.data.objects.new(nome + "_Salada", _SALADA); C_SOLTO.objects.link(t_); t_.location = pos(.132, -.071); t_.rotation_euler = (0, 0, rz)
    else:
     for j, (sx_, sy_, cor_) in enumerate(((-.02, -.03, "salada"), (.018, -.028, "salada"), (-.016, .005, "salada"), (.02, .008, "salada"),
                                           (0, .035, "salada"), (-.004, -.008, "salada"), (.015, .036, "tomate"), (-.02, .036, "tomate"))):
        px, py, pz = pos(.132 + sx_, -.074 + sy_)                                 # alface amontoada e rodelas de tomate
        esfera(nome + "_Salada", .024 if cor_ == "salada" else .016, (px, py, pz + .008 + (j % 3) * .003), M[cor_], C_SOLTO, sub=1, esc=(1, 1.2, .35))
    px, py, pz = pos(-.188, 0); box(nome + "_Colher", (.016, .17, .004), (px, py, pz + .003), M["colher"], C_SOLTO, rot=(0, 0, rz))
_n_dv = [0]
def prato_servido(nome, x, y, z):
    if _PRATO_DV:                                                         # 8 pratos no maximo (~4,7 mil triangulos cada)
        if _n_dv[0] >= 8: return
        _n_dv[0] += 1; t_ = bpy.data.objects.new(nome, _PRATO_DV); C_SOLTO.objects.link(t_); t_.location = (x, y, z); t_.rotation_euler = (0, 0, _rf.uniform(0, 2 * PI)); return
    cyl(nome + "_Prato", .11, .1, .015, (x, y, z + .008), M["prato_pl"], C_SOLTO, seg=20)
    cyl(nome + "_Arroz", .055, .06, .02, (x - .03, y + .02, z + .02), M["arroz"], C_SOLTO, seg=12)
    cyl(nome + "_Feijao", .04, .045, .015, (x + .045, y + .01, z + .018), M["feijao"], C_SOLTO, seg=12)
    if _rf.random() < .5: cyl(nome + "_Mistura", .03, .035, .02, (x, y - .05, z + .02), M[_rf.choice(("frango", "macarrao", "salada"))], C_SOLTO, seg=10)
    box(nome + "_Colher", (.16, .015, .004), (x + .02, y - .085, z + .018), M["colher"], C_SOLTO, rot=(0, 0, _rf.uniform(-.3, .3)))
for x, y in _rf.sample(_mesas, 9):
    zt = FZ + .757
    vagas = _rf.sample([(dx, dy) for dx in (-1.1, -.55, 0, .55, 1.1) for dy in (-.2, .2)], _rf.randint(2, 4))   # lugares sem sobrepor
    for dx, dy in vagas:
        bx, by = x + dx + _rf.uniform(-.04, .04), y + dy
        rz_ = _rf.uniform(-.2, .2)
        tem = bandeja_mesa("Refeitorio_Bandeja_Mesa", bx, by, zt, rz_, M[_rf.choice(("bandeja", "bandeja_l"))])
        if tem and _rf.random() < .8: comida_na_bandeja("Refeitorio_Comida", bx, by, zt, rz_); _n_pr += 1
        if _rf.random() < .5: copo("Refeitorio_Copo", bx + .27, by + _rf.uniform(-.05, .05), zt)        # ao lado da bandeja, na mesa
    if _rf.random() < .4:
        cyl("Refeitorio_Jarra_Suco", .06, .055, .2, (x + _rf.uniform(-.8, .8), y, zt + .1), M["suco"], C_SOLTO, seg=14)
    if _rf.random() < .4:                                                               # mochila largada no banco
        box("Refeitorio_Mochila_Banco", (.3, .2, .36), (x + _rf.uniform(-1.1, 1.1), y + _rf.choice((-.72, .72)), FZ + .47 + .18), M["moc_%d" % _rf.randrange(6)], C_SOLTO,
            rot=(_rf.uniform(-.15, .15), 0, _rf.uniform(-.5, .5)), bevel=.05)
say("[DETALHE] refeitorio: comida no balcao e %d pratos servidos" % _n_pr)
# 8) mesa do professor com material (pedido do autor, 02/12): diario de classe, pilha de cadernos corrigidos, estojo e apagador
M.update({"diario": mat("Diario_Classe", "#1f3d66", .6), "estojo": mat("Estojo_Tecido", "#5b2a6e", .8), "apagador_mad": mat("Apagador_Madeira", "#b8875a", .6),
          "feltro": mat("Apagador_Feltro", "#3b3b3e", .95)})
_rp = random.Random(55); _n_mesa = 0
for nome, x0 in (("Sala_201", 10.0), ("Sala_202", 20.0), ("Sala_203", 30.0), ("Sala_204", 10.0)):
    yc = QUADRO_Y.get(nome); mx_, my_ = x0 + 1.4, yc + 2.2
    ok, loc, nor, ob = _raio_ate(Vector((mx_, my_, P1Z + 1.6)), Vector((0, 0, -1)), 1.4)
    if not ok or not (P1Z + .6 < loc.z < P1Z + .9): say("[DETALHE] %s: tampo da mesa nao achado" % nome); continue
    zt = loc.z
    box(nome + "_Diario_Classe", (.24, .32, .022), (mx_ - .05, my_ - .32, zt + .011), M["diario"], C_SOLTO, rot=(0, 0, _rp.uniform(-.15, .15)), bevel=.004)
    for k in range(_rp.randint(5, 8)):                                            # cadernos dos alunos empilhados, meio tortos
        box(nome + "_Cadernos_Pilha", (.2, .28, .012), (mx_ + .02 + _rp.uniform(-.01, .01), my_ + .3 + _rp.uniform(-.01, .01), zt + .006 + k * .0125),
            M["cad_%d" % _rp.randrange(6)], C_SOLTO, rot=(0, 0, _rp.uniform(-.12, .12)))
    box(nome + "_Estojo", (.2, .07, .05), (mx_ + .12, my_ - .02, zt + .025), M["estojo"], C_SOLTO, rot=(0, 0, PI / 2 + _rp.uniform(-.3, .3)), bevel=.02)
    ga = _rp.uniform(0, PI)
    box(nome + "_Apagador", (.14, .05, .025), (mx_ - .13, my_ + .05, zt + .0225), M["apagador_mad"], C_SOLTO, rot=(0, 0, ga), bevel=.004)
    box(nome + "_Apagador_Feltro", (.14, .05, .01), (mx_ - .13, my_ + .05, zt + .005), M["feltro"], C_SOLTO, rot=(0, 0, ga))
    _n_mesa += 1
say("[DETALHE] material na mesa do professor em %d salas" % _n_mesa)
trocar_peca("quadro_avisos_direcao_realista.glb", [_obs(r"^Direcao_Quadro_(Avisos|Papel)")])
# direcao como a referencia do autor (07/12): na parede da porta (x = -2, face em -1,90, virada para +x) o banco azul de 2 lugares
# com os 3 desenhos infantis em cima (ponte, arvore, criancas, da porta para o fundo); na parede do fundo (y = YC0, face em
# YC0 - ,125, virada para -y) relogio e calendario 2026 a esquerda do quadro de avisos. Os modelos tem a frente em -y: cada um
# e deslocado para as costas ficarem em y = 0 e encostarem na face da parede.
_n = 0
for arq, x, y, z, rz in (("direcao_banco_azul", -1.90, 7.3, FZ, PI / 2),
                         ("direcao_quadro_ponte", -1.90, 6.68, FZ + 1.78, PI / 2), ("direcao_quadro_arvore", -1.90, 7.3, FZ + 1.78, PI / 2),
                         ("direcao_quadro_criancas", -1.90, 7.92, FZ + 1.78, PI / 2),
                         ("direcao_relogio", -.25, YC0 - .125, FZ + 2.3, 0), ("direcao_calendario", .6, YC0 - .125, FZ + 1.62, 0),
                         # armario baixo (1,20 x 0,45 x 0,80) a direita do quadro de avisos, sob o ar-condicionado, com organizador e livros
                         # em cima; planta no canto, entre o armario e a estante (referencia do autor, 07/12)
                         ("direcao_armario_baixo", 3.95, YC0 - .125, FZ, 0), ("direcao_organizador", 3.62, YC0 - .2, FZ + .8, 0),
                         ("direcao_pilha_livros", 4.3, YC0 - .26, FZ + .8, 0), ("direcao_planta", 4.98, YC0 - .16, FZ, 0)):
    _me = _malha_glb(arq + "_realista.glb")
    if not _me: continue
    _ym = max(v.co.y for v in _me.vertices); _me.transform(Matrix.Translation((0, -_ym - .002, 0)))
    _t = bpy.data.objects.new("Direcao_" + arq.split("_", 1)[1] + "_Autor", _me); C_SOLTO.objects.link(_t)
    _t.location = (x, y, z); _t.rotation_euler = (0, 0, rz); _n += 1
if _n: bloqueio("Bloqueio_Direcao_Banco", (.52, 1.12, .9), (-1.64, 7.3, FZ + .45))
if _n: bloqueio("Bloqueio_Direcao_Armario", (1.2, .45, .85), (3.95, YC0 - .35, FZ + .42)); bloqueio("Bloqueio_Direcao_Planta", (.5, .5, 1.0), (4.98, YC0 - .55, FZ + .5))
say("[AUTOR] direcao: %d peca(s) da referencia (banco, desenhos, relogio, calendario, armario, planta)" % _n)
trocar_peca("placa_escola_realista.glb", [sorted([c for c in bpy.data.objects["Placa_Escola"].children if c.type == "MESH"], key=lambda c: not c.name.startswith("Placa_Escola_Chapa"))]
            if "Placa_Escola" in bpy.data.objects else [])
trocar_peca("gravador_cameras_sujo_realista.glb", [_obs(r"^I_Monitor_Cameras_DVR")])
trocar_peca("telefone_sujo_realista.glb", [_obs(r"^I_Telefone_Base") + _obs(r"^I_Telefone_Fone")])
trocar_peca("coifa_sujo_realista.glb", [_obs(r"^Cozinha_Coifa$")])
if "Cozinha_Coifa" in bpy.data.objects:            # coifa nova e mais funda: costas na parede, duto proprio ate o teto
    for o in _obs(r"^Cozinha_Coifa_Duto"): bpy.data.objects.remove(o, do_unlink=True)
    bpy.data.objects["Cozinha_Coifa"].location.y -= .205
# a cuba nova desce 13 cm para dentro da bancada: abre o furo no tampo de inox para ela aparecer
_cuba, _banc = bpy.data.objects.get("Cozinha_Pia_Cuba"), bpy.data.objects.get("Cozinha_Bancada")
if _cuba and _banc:
    bpy.context.view_layer.update()
    pts = [_cuba.matrix_world @ Vector(c) for c in _cuba.bound_box]
    _c = sum(pts, Vector()) / 8; _d = Vector((max(p.x for p in pts) - min(p.x for p in pts), max(p.y for p in pts) - min(p.y for p in pts), 0))
    _me = bpy.data.meshes.new("Furo_Cuba"); _bm = bmesh.new(); bmesh.ops.create_cube(_bm, size=1); _bm.to_mesh(_me); _bm.free()
    _fu = bpy.data.objects.new("Furo_Cuba", _me); scene.collection.objects.link(_fu)
    _fu.location = (_c.x, _c.y, max(p.z for p in pts) - .1); _fu.scale = (_d.x - .04, _d.y - .04, .2)
    _mb = _banc.modifiers.new("furo", "BOOLEAN"); _mb.operation = "DIFFERENCE"; _mb.object = _fu; _mb.solver = "EXACT"
    bpy.context.view_layer.update()
    _nm = bpy.data.meshes.new_from_object(_banc.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    _banc.modifiers.clear(); _banc.data = _nm; bpy.data.objects.remove(_fu, do_unlink=True)

# ---- SALA 203 TRANCADA (pedido do autor, 02/12): nenhuma parte da historia acontece nela. Sai tudo o que fica dentro
#      (carteiras, estante, quadros, mochilas, luzes, adesivos...) para economizar poligonos; ficam paredes, piso, forro e
#      janelas (de fora continua parecendo uma sala). A porta fica fechada, com a macaneta do autor dos dois lados.
_x0, _x1, _y0, _y1 = 30.0, 40.0, .5, PC0
def _dentro_203(o):
    if "Sala_203" in o.name: return True
    if not any(c in (C_SOLTO, C_MOV, C_LUZ, C_INT) for c in o.users_collection): return False
    if o.type == "LIGHT": c_ = o.matrix_world.translation
    elif o.type == "MESH": c_ = sum((o.matrix_world @ Vector(b_) for b_ in o.bound_box), Vector()) / 8
    else: return False
    return _x0 + .05 < c_.x < _x1 - .05 and _y0 + .05 < c_.y < _y1 - .05 and P1Z - .2 < c_.z < P1Z + PD1 + .3
_fora = [o for o in bpy.data.objects if _dentro_203(o)]
_tri203 = sum(sum(len(pl.vertices) - 2 for pl in o.data.polygons) for o in _fora if o.type == "MESH")
for o in _fora: bpy.data.objects.remove(o, do_unlink=True)
box("Sala_203_Porta_Trancada", (.9, .04, 2.08), (34.95, PC0, P1Z + 1.04), M["porta_amarela"], C_PAV)
if _mac:
    _dz = P1Z - FZ
    for me_, sy in ((_mac, 1), (_mac_esp, -1)):                                   # corredor (+y) e dentro da sala (-y)
        _t = bpy.data.objects.new("Sala_203_Porta_Macaneta", me_); C_SOLTO.objects.link(_t); _t.location = (34.95 + .34, PC0 + sy * .02, _dz)
bloqueio("Bloqueio_Porta_203", (1.0, .2, 2.2), (34.95, PC0, P1Z + 1.1))
say("[SALA 203] trancada: %d objetos retirados (~%d triangulos)" % (len(_fora), _tri203))
# cafe da recepcao e jarras/copos do refeitorio: modelos do autor (03/12)
trocar_peca("garrafa_termica_realista.glb", [_obs(r"^Recepcao_Garrafa_Termica")])
trocar_peca("copinhos_cafe_realista.glb", [_obs(r"^Recepcao_Copinho_Cafe")])
trocar_peca("copo_plastico_realista.glb", _cada(r"^Recepcao_Copinho_Usado(\.\d+)?$") + _cada(r"^Refeitorio_Copo(\.\d+)?$"))
trocar_peca("jarra_suco_realista.glb", _cada(r"^Refeitorio_Jarra_Suco(\.\d+)?$"), girar_acaso=True)
# cozinha: balde e rodo do autor (03/12)
trocar_peca("mochila_chao_sujo_realista.glb", _cada(r"^Refeitorio_Mochila_Banco(\.\d+)?$"), dec=.12, girar_acaso=True)   # a mesma mochila das salas (pedido do autor, 04/12)
trocar_peca("cozinha_balde_realista.glb", [_obs(r"^Cozinha_Balde$")])
# mesa do professor (07/12): diario, cadernos, estojo e apagador do autor (exportados da Sala_201, que e a 1a em ordem -> mesma referencia)
def _por_sala(sufixos):
    gs = {}
    for o in _obs(r"^Sala_\d+_(%s)(\.\d+)?$" % sufixos): gs.setdefault(o.name.split("_")[1], []).append(o)
    return [sorted(g, key=lambda o: (o.name.count("_"), o.name)) for _, g in sorted(gs.items())]
trocar_peca("sala_mesa_prof_diario_classe_realista.glb", _por_sala("Diario_Classe"))
trocar_peca("sala_mesa_prof_cadernos_pilha_realista.glb", _por_sala("Cadernos_Pilha"))
trocar_peca("sala_mesa_prof_estojo_realista.glb", _por_sala("Estojo"))
trocar_peca("sala_mesa_prof_apagador_realista.glb", _por_sala("Apagador|Apagador_Feltro"))
trocar_peca("refeitorio_balcao_servir_realista.glb", [_obs(r"^Refeitorio_Balcao$") + _obs(r"^Refeitorio_(Balcao_(Cuba|Vidro|Vidro_Suporte)|Comida|Concha)(\.\d+)?$")])   # balcao do autor (04/12): estrutura, 6 cubas com comida, utensilios e vidro; trilho fica
trocar_peca("refeitorio_mesa_com_bancos_realista.glb", _cada(r"^Refeitorio_Mesa(\.\d+)?$"))   # mesa com bancos do autor (07/12), as 16 do refeitorio (3,2 mil tri cada)
trocar_peca("cozinha_cebola_realista.glb", _cada(r"^Cozinha_Cebola(\.\d+)?$"), girar_acaso=True)   # cebola do autor (07/12), as 5 da mesa de preparo
trocar_peca("cozinha_concha_realista.glb", [_obs(r"^Cozinha_Concha(_Cabo)?(\.\d+)?$")])   # jogo de 3 conchas do autor (04/12) pendurado na barra
trocar_peca("cozinha_pano_prato_realista.glb", [_obs(r"^Cozinha_Pano_(Prato|Faixa)(\.\d+)?$")])   # pano do autor (04/12), pendurado na bancada
trocar_peca("cozinha_rodo_realista.glb", [_obs(r"^Cozinha_Rodo(_Cabo)?$")])
trocar_peca("cozinha_saco_arroz_realista.glb", _cada(r"^Cozinha_Saco_Arroz(\.\d+)?$"))
trocar_peca("cozinha_tabua_realista.glb", [_obs(r"^Cozinha_Tabua$")])
trocar_peca("cozinha_escorredor_pratos_realista.glb", [_obs(r"^Cozinha_Escorredor_Pratos$") + _obs(r"^Cozinha_Escorredor_Prato(\.\d+)?$")])   # escorredor primeiro: os pratos de pe giram
def _com_partes(base, partes):   # cada copia junto com as partes de mesmo sufixo (.001 com .001)
    gs = []
    for o in _obs(r"^%s(\.\d+)?$" % base):
        suf = o.name[len(base):]; gs.append([o] + [bpy.data.objects[p_ + suf] for p_ in partes if (p_ + suf) in bpy.data.objects])
    return gs
trocar_peca("cozinha_fardo_alimentos_realista.glb", _com_partes("Cozinha_Fardo", ("Cozinha_Fardo_Faixa",)))
trocar_peca("cozinha_galao_agua_realista.glb", _com_partes("Cozinha_Galao", ("Cozinha_Galao_Gargalo", "Cozinha_Galao_Tampa")))
trocar_peca("cozinha_mesa_preparo_realista.glb", [_obs(r"^Cozinha_Mesa_Preparo$") + _obs(r"^Cozinha_Mesa_Preparo_(Prateleira|Pe)(\.\d+)?$")])
trocar_peca("cozinha_bacia_realista.glb", [_obs(r"^Cozinha_Bacia$")])
trocar_peca("cozinha_oleo_realista.glb", _cada(r"^Cozinha_Oleo(\.\d+)?$"))
# talher das bandejas: o garfo do autor da Violencia Domestica, deitado (talher_garfo.glb vem em pe; modelo com 3,19 de comprimento -> 17 cm; 9,8 mil tri -> ~1 mil)
trocar_peca("talher_garfo_deitado.glb", _cada(r"^Refeitorio_Comida_Colher(\.\d+)?$"), sem_mat=bpy.data.materials.get("Talher_Inox"), dec=.1, escala=.17 / 3.194)
# ------------------------------------------------------------------ rodape de granilite (pedido do autor, 03/12)
# Faixa de 10 cm da mesma pedra do piso, saltando 1,5 cm da parede, em toda parede interna de reboco que encosta num piso
# de granilite (corredores, salas, recepcao, direcao, refeitorio). Banheiro e cozinha (azulejo ate o chao) e o lado de
# fora ficam sem. As portas ficam livres sozinhas: cada trecho de parede e um objeto e o vao da porta nao tem parede.
# Para TIRAR: RODAPE = False e rodar o bake de novo.
RODAPE = True
if RODAPE:
    bpy.context.view_layer.update(); _dg = bpy.context.evaluated_depsgraph_get()
    _PISOS_ROD = {"Piso_Granilite", "Piso_Corredor", "Piso_Direcao"}
    _DECAL = ("Sujeira", "Img_", "Rodape", "Umidade", "Infiltracao", "Mancha", "Fissura", "Desgaste")   # adesivos: o raio atravessa
    _RH, _RT, _PS = .10, .022, .02                                  # 2,2 cm: cobre a barra azul pintada (sai 1,8 cm)
    def _piso_rod(x, y, zb):
        o_ = Vector((x, y, zb + .04)); ok = False
        for _ in range(8):                                             # atravessa adesivos e a marcacao do extintor no chao
            ok, loc, nor, _i, ob, _m = scene.ray_cast(_dg, o_, Vector((0, 0, -1)), distance=.2)
            if not ok or not (ob and (ob.name.startswith("Extintor_") or any(k_ in ob.name for k_ in _DECAL))): break
            o_ = loc + Vector((0, 0, -.002))
        if not ok or not ob or abs(nor.z) < .9 or not ob.material_slots: return None       # piso do corredor de cima tem a face para baixo
        m_ = ob.material_slots[0].material
        return (m_, loc.z) if m_ and m_.name in _PISOS_ROD else None
    _paredes = [o for o in bpy.data.objects if o.type == "MESH" and o.material_slots and o.material_slots[0].material
                and o.material_slots[0].material.name in ("Reboco_Interno", "Fachada_Branca") and not o.name.startswith(("Sujeira", "Img_", "Rodape"))]
    _n_rod = [0, 0.0]
    for w_ in _paredes:
        bb = [w_.matrix_world @ Vector(c) for c in w_.bound_box]
        mn = Vector([min(v[i] for v in bb) for i in range(3)]); mx = Vector([max(v[i] for v in bb) for i in range(3)])
        dx, dy = mx.x - mn.x, mx.y - mn.y
        if min(dx, dy) > .45 or max(dx, dy) < .1 or mx.z - mn.z < .25: continue
        ax = 0 if dx >= dy else 1; tx = 1 - ax                         # ax = comprimento, tx = espessura
        col_ = w_.users_collection[0]
        for sd in (-1, 1):
            f_ = (mx[tx] if sd > 0 else mn[tx])
            n_ = max(1, int((mx[ax] - mn[ax]) / _PS)); run = []
            def fecha(run):
                if len(run) < 3: return
                a_, b_ = run[0][0] - _PS / 2, run[-1][0] + _PS / 2; zf_ = min(r[2] for r in run)
                ms_ = [r[1] for r in run]; m_ = max(set(ms_), key=ms_.count)      # dois pisos no mesmo nivel: o que mais aparece
                c_ = [0, 0]; c_[ax] = (a_ + b_) / 2; c_[tx] = f_ + sd * _RT / 2
                t_ = [0, 0]; t_[ax] = b_ - a_; t_[tx] = _RT
                box("Rodape_Granilite", (t_[0], t_[1], _RH), (c_[0], c_[1], zf_ + _RH / 2 - .002), m_, col_, bevel=.003)
                _n_rod[0] += 1; _n_rod[1] += b_ - a_
            for k in range(n_):
                u_ = mn[ax] + (k + .5) * (mx[ax] - mn[ax]) / n_
                p_ = [0, 0]; p_[ax] = u_; p_[tx] = f_ + sd * .03
                r_ = _piso_rod(p_[0], p_[1], mn.z)
                if r_:                                                 # tem que bater na propria parede: vao (sem parede), porta
                    q_ = [0, 0]; q_[ax] = u_; q_[tx] = f_ + sd * .07; dh_ = [0, 0]; dh_[tx] = -sd      # fechada, batente ou movel encostado = sem rodape
                    oh_ = Vector((q_[0], q_[1], r_[1] + .05)); dv_ = Vector((dh_[0], dh_[1], 0)); bate = False
                    for _ in range(6):
                        okh, lh_, _n, _i, obh, _m = scene.ray_cast(_dg, oh_, dv_, distance=.12)
                        if not okh: break
                        mn_ = obh.material_slots[0].material.name if obh.material_slots and obh.material_slots[0].material else ""
                        if obh is w_ or (mn_ in ("Reboco_Interno", "Fachada_Branca") and abs((lh_ - oh_).dot(dv_) - .07) < .01): bate = True; break
                        if any(k_ in obh.name for k_ in _DECAL) or mn_ == "Barra_Azul": oh_ = lh_ + dv_ * .001; continue
                        break
                    if not bate: r_ = None
                if r_:   # cor: o piso que se ve no meio do ambiente (perto da parede a faixa do corredor invade a sala)
                    p2_ = [0, 0]; p2_[ax] = u_; p2_[tx] = f_ + sd * .35
                    r2_ = _piso_rod(p2_[0], p2_[1], mn.z)
                    if r2_: r_ = (r2_[0], r_[1])
                if r_: run.append((u_, r_[0], r_[1]))
                else:
                    fecha(run); run = [(u_, r_[0], r_[1])] if r_ else []
            fecha(run)
    say("[RODAPE] %d trechos, %.0f m de rodape de granilite" % (_n_rod[0], _n_rod[1]))
bpy.data.collections.remove(C_TMP)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(AQUI, "ciep.blend"))
tris = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in scene.objects if o.type == "MESH")
say("cena salva: %d objetos, %d triangulos (antes da otimizacao)" % (len(scene.objects), tris))
say("medidas ESTIMADAS: %s" % MEDIDAS_ESTIMADAS)

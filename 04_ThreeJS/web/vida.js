/*
  Vida da escola (so no site, sem bake):
  - ventiladores de parede das salas girando e oscilando (a chapa de fixacao vem do bake; motor, grade e helice daqui)
  - lampada fluorescente do corredor do 1o andar (perto da Sala 201) piscando de leve
  - modo normal: alunos de uniforme andando e conversando no patio, criancas correndo na quadra,
    e uma professora passando pela galeria. Somem na missao Sala 201 e quando a ameaca fica ativa.
  Coordenadas: planta do Blender (x, y, z) -> cena web (x, z, -y).
*/
import * as THREE from 'three';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';

export async function iniciarVida(H) {
  const { scene, camera, ctx, personagem, animar, B, olharPara } = H;
  const ilum = m => (ctx?.iluminar ? ctx.iluminar(m) : m);
  const P1Z = 3.5;                                                // piso do 1o andar (FZ + 3,35)

  /* ---------------- ventiladores de parede ----------------
     Leve para o Quest: as pecas de cada ventilador viram 2 malhas (cabeca e helice), e os bracos de todos viram 1. */
  const mVent = ilum(new THREE.MeshStandardMaterial({ color: 0x232427, roughness: .5, metalness: .25, side: THREE.DoubleSide }));
  const junta = (pecas) => mergeGeometries(pecas.map(([g, pos, rot]) => { g = g.toNonIndexed(); g.deleteAttribute('uv');
    return g.applyMatrix4(new THREE.Matrix4().compose(new THREE.Vector3(...pos), new THREE.Quaternion().setFromEuler(new THREE.Euler(...rot)), new THREE.Vector3(1, 1, 1))); }));
  const centro = -.27, Q = Math.PI / 2;
  const pecasCab = [[new THREE.CylinderGeometry(.085, .095, .2, 14), [-.08, 0, 0], [0, 0, Q]], [new THREE.CylinderGeometry(.04, .04, .02, 12), [centro - .065, 0, 0], [0, 0, Q]]];
  // grade fechada: faixa lateral em volta, aros concentricos e raios na frente e atras (como a grade de um ventilador de verdade)
  pecasCab.push([new THREE.CylinderGeometry(.262, .262, .1, 40, 1, true), [centro, 0, 0], [0, 0, Q]]);
  for (const dx of [-.06, .06]) {
    pecasCab.push([new THREE.TorusGeometry(.262, .007, 6, 40), [centro + dx, 0, 0], [0, Q, 0]]);
    for (const r of [.085, .17]) pecasCab.push([new THREE.TorusGeometry(r, .0035, 4, 28), [centro + dx * 1.08, 0, 0], [0, Q, 0]]);
    for (let k = 0; k < 16; k++) { const a = k / 16 * Math.PI * 2; pecasCab.push([new THREE.BoxGeometry(.004, .25, .004), [centro + dx * 1.1, Math.cos(a) * .135, Math.sin(a) * .135], [a, 0, 0]]); }
  }
  const GEO_CAB = junta(pecasCab);
  const pecasHel = [[new THREE.CylinderGeometry(.035, .035, .05, 10), [0, 0, 0], [0, 0, Q]]];
  for (let k = 0; k < 3; k++) { const a = k / 3 * Math.PI * 2; pecasHel.push([new THREE.BoxGeometry(.01, .2, .09), [0, Math.cos(a) * .12, Math.sin(a) * .12], [a, .35, 0]]); }
  const GEO_HEL = junta(pecasHel);
  const ventiladores = [], bracos = [];
  function ventilador(xParede, yb, zb) {                         // parede em x = xParede, ventilador virado para -x (a sala)
    const base = new THREE.Group(); base.position.set(xParede - .12, zb, -yb); scene.add(base);
    bracos.push([new THREE.BoxGeometry(.1, .05, .05), [xParede - .07, zb, -yb], [0, 0, 0]]);
    const osc = new THREE.Group(); base.add(osc);                // oscila de um lado para o outro (eixo vertical)
    const cab = new THREE.Mesh(GEO_CAB, mVent); cab.rotation.z = .25; osc.add(cab);      // inclinado para baixo, para os alunos
    const helice = new THREE.Mesh(GEO_HEL, mVent); helice.position.x = centro; cab.add(helice);
    ventiladores.push({ osc, helice, fase: Math.random() * 6, vel: 22 + Math.random() * 6 });
  }
  for (const [x1, y0, y1] of [[20, .5, 9.5], [30, .5, 9.5], [40, .5, 9.5], [20, 12.5, 21.5]]) for (const y of [y0 + .9, y1 - .9]) ventilador(x1, y, P1Z + 2.55);
  for (const y of [13.9, 18.1]) ventilador(12, y, .15 + 2.55);   // sala 104 (terreo)
  scene.add(new THREE.Mesh(junta(bracos), mVent));

  /* ---------------- lampada piscando (corredor do 1o andar, perto da Sala 201) ---------------- */
  const mTubo = new THREE.MeshBasicMaterial({ color: 0xffffff, toneMapped: false });
  const tubo = new THREE.Mesh(new THREE.BoxGeometry(1.24, .05, .12), mTubo); tubo.position.set(17, P1Z + 3.0 - .055, -11); scene.add(tubo);
  const COR_ON = new THREE.Color(0xeef4ff).multiplyScalar(1.6), COR_OFF = new THREE.Color(0x3a3d44);
  let piscaAte = 0, proxPisca = performance.now() + 3000;

  /* ---------------- gente no patio (modo normal) ---------------- */
  const pessoas = [];
  let uniformizar = null, cabeloCor = null;
  try { ({ uniformizar, cabeloCor } = await import('./' + H.HQ('crise.js'))); } catch (e) { }
  await H.carregarPapeis?.(p => /^refem_|^professora$/.test(p));
  // o piso da quadra fica 9 cm acima do patio (planta: x 33,5..51, y -36,2..-11,3): sem isso os pes afundavam
  const pisar = n => { const x = n.position.x, z = n.position.z; n.position.y = (x > 33.5 && x < 51 && z > 11.3 && z < 36.2) ? .239 : .15; };
  function pessoa(papel, nome, alt, rota, { vel = 1.1, anim = 'andando', pausa = [2, 5], uniforme = true, cabelo = null, fixo = null, dy = 0, apoio = 0, abrigo = false } = {}) {
    const n = personagem(papel, nome, 0x3d4045, alt);
    n.userData.modelo?.traverse(o => { if (o.isMesh) o.material = Array.isArray(o.material) ? o.material.map(m => ilum(m.clone())) : ilum(o.material.clone()); });
    if (uniforme && uniformizar && /^refem_/.test(papel)) uniformizar(n, papel);
    if (cabelo && cabeloCor) cabeloCor(n, cabelo, papel);
    const p = { n, rota: rota.map(([x, y]) => B(x, y)), i: 1, vel, anim, pausa, espera: Math.random() * 3, fixo, dy, apoio, abrigo };
    n.position.copy(p.rota[0]); pisar(n); n.position.y += dy;        // dy: sentado num banco/degrau (a animacao do Mixamo ja abaixa a pelve)
    if (fixo) { n.rotation.y = fixo.giro; animar(n, fixo.anim || 'parada', 1e6, 0); n.userData.base = fixo.anim || 'parada';
      const ac = n.userData.acoes?.[fixo.anim]; if (ac && fixo.anim !== 'pular_corda' && !/^(fut|gol)_/.test(fixo.anim)) ac.time = Math.random() * ac.getClip().duration; }      // cada um num ponto da animacao (nao ficam sincronizados)
    if (n.userData.acoes?.[anim]) n.userData.acoes[anim].timeScale = anim === 'correndo' ? 1 : vel / 1.2;
    scene.add(n); pessoas.push(p); return p;
  }
  // alunos caminhando pelo patio (longe da passarela e dos bancos)
  pessoa('refem_menino_a', 'Aluno', 1.55, [[-30, -10], [-13, -16], [-24, -18]], { vel: 1.1 });
  pessoa('refem_menina_b', 'Aluna', 1.5, [[11, -13.5], [30, -15], [33, -11]], { vel: 1.0, cabelo: '#2b1d14' });
  pessoa('refem_menina_a', 'Aluna', 1.48, [[31, -12.5], [12, -12], [9, -16]], { vel: 1.05 });
  // dois conversando perto dos mastros
  const menino = pessoa('refem_menino_b', 'Aluno', 1.52, [[-11.4, -9.6]], { fixo: { giro: olharPara(1, -.3), anim: 'parada' } });
  pessoa('refem_menina_b', 'Aluna', 1.47, [[-10.5, -9.85]], { fixo: { giro: olharPara(-1, .3), anim: 'parada' }, cabelo: '#5a3b22' });
  // futebol na quadra: so estes dois meninos (um ataca, o outro fica no gol); animacoes do Mixamo (fut_*, gol_*)
  pessoa('refem_menino_a', 'Aluno', 1.45, [[42.25, -21]], { fixo: { giro: olharPara(0, -1), anim: 'fut_parado' } });
  pessoa('refem_menino_b', 'Aluno', 1.47, [[42.25, -34.2]], { fixo: { giro: olharPara(0, 1), anim: 'gol_parado' } });
  // aluna pulando corda no patio (Mixamo "Jumping Rope"); a corda gira entre as maos, passando sob os pes no alto do pulo
  const corda = (() => {
    const p = pessoa('refem_menina_a', 'Aluna', 1.42, [[-3.5, -15.5]], { fixo: { giro: olharPara(0, 1), anim: 'pular_corda' }, cabelo: '#3a2416' });
    const n = p.n, ac = n.userData.acoes?.pular_corda; if (!ac) { if (n.userData.acoes?.parada) animar(n, 'parada', 1e6, 0); return null; }
    let mE, mD; n.traverse(o => { if (/L[ _]Hand$/.test(o.name)) mE = o; if (/R[ _]Hand$/.test(o.name)) mD = o; });
    if (!mE || !mD) return null;
    // momentos do alto de cada pulo, tirados da propria animacao (componente vertical da pelve)
    const tr = ac.getClip().tracks.find(t => /Pelvis.*\.position$/.test(t.name)); const alto = [];
    if (tr) {
      const v = tr.values, N = tr.times.length, med = [0, 1, 2].map(c => { let s = 0, q = 0; for (let i = 0; i < N; i++) { s += v[i * 3 + c]; q += v[i * 3 + c] ** 2; } return q / N - (s / N) ** 2; });
      const c = med.indexOf(Math.max(...med));
      for (let i = 1; i < N - 1; i++) if (v[i * 3 + c] > v[(i - 1) * 3 + c] && v[i * 3 + c] >= v[(i + 1) * 3 + c]) alto.push(tr.times[i]);
    }
    const dur = ac.getClip().duration;
    // corda: meia elipse fixa (das maos ate ,85 m de "barriga"), que gira em volta da linha entre as maos
    const pts = []; for (let k = 0; k <= 20; k++) { const a = Math.PI * k / 20; pts.push(new THREE.Vector3(-Math.cos(a) * .5, -Math.sin(a) * .85, 0)); }
    const m = new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), 24, .006, 4), new THREE.MeshBasicMaterial({ color: 0xd84a3a }));
    scene.add(m);
    const pe = new THREE.Vector3(), pd = new THREE.Vector3(), eixo = new THREE.Vector3(), q = new THREE.Quaternion(), X = new THREE.Vector3(1, 0, 0);
    return { p, m, atualizar() {
      mE.getWorldPosition(pe); mD.getWorldPosition(pd);
      const t = ac.time % dur; let ang;
      if (alto.length > 1) { let k = alto.findIndex(a => a > t); if (k < 0) k = alto.length; const a0 = k ? alto[k - 1] : alto[alto.length - 1] - dur, a1 = k < alto.length ? alto[k] : alto[0] + dur; ang = 2 * Math.PI * (t - a0) / (a1 - a0); }
      else ang = 2 * Math.PI * t / .55;
      eixo.subVectors(pe, pd); const w = eixo.length(); eixo.normalize();
      m.position.addVectors(pe, pd).multiplyScalar(.5); m.scale.set(Math.max(.4, w), 1, 1);
      q.setFromUnitVectors(X, eixo); m.quaternion.copy(q); m.rotateX(ang);       // ang 0 = corda embaixo (alto do pulo)
    } };
  })();
  const BANCO = .1, ARQ_X = 52.6, ARQ_DY = .5, CART_DX = .45, CART_DY = .05;      // alturas dos assentos acima do chao (ajustadas no site)
  const ENC = [-9.95, -.24, olharPara(0, -1)];      // de costas para a face sul do pilar da arcada (y -0,17), de frente para o patio
  // mais vida (animacoes do Mixamo): sentados nos bancos e a sombra da arvore, no celular, torcida na arquibancada, turma 901 na sala 104
  const AL = (papel, x, y, giro, anim, o = {}) => pessoa(papel, /menina/.test(papel) ? 'Aluna' : 'Aluno', o.alt || (/menina/.test(papel) ? 1.5 : 1.54), [[x, y]], { fixo: { giro, anim }, ...o });
  const SUL = olharPara(0, -1), OESTE = olharPara(-1, 0);
  // banco do patio (-14,-7): dois conversando; banco (14,-7): uma descansando
  AL('refem_menino_b', -14.45, -7.05, olharPara(.45, -1), 'sentado_conversando', { dy: BANCO });            // ele conta, ela escuta (virados um para o outro)
  AL('refem_menina_b', -13.55, -7.05, olharPara(-.45, -1), 'sentado_respirando', { dy: BANCO, cabelo: '#1c1410' });
  AL('refem_menina_b', 14.3, -7.05, SUL, 'sentado_respirando', { dy: BANCO, cabelo: '#6b4526' });
  // na sombra do jacaranda: sentados no chao
  AL('refem_menino_a', -22.4, -24.6, olharPara(-.4, 1), 'sentado_chao');
  AL('refem_menina_a', -21.9, -22.6, olharPara(-1, -.3), 'sentado_reclinado', { cabelo: '#2b1d14' });
  AL('refem_menino_a', -25.6, -22.7, olharPara(.8, -.6), 'chutando_sentado', { alt: 1.5 });
  // no celular
  AL('refem_menino_a', 5.5, -10.5, olharPara(.3, 1), 'celular_em_pe', { alt: 1.58 });
  AL('refem_menina_a', 20.5, -9.2, olharPara(-1, -.4), 'celular_falando', { cabelo: '#3a2416' });
  pessoa('refem_menino_a', 'Aluno', 1.56, [[-6, -14], [8, -19], [2, -12.5]], { vel: .75, anim: 'celular_andando_m' });
  pessoa('refem_menina_a', 'Aluna', 1.5, [[24, -20], [8, -22], [18, -17]], { vel: .7, anim: 'celular_andando_f', cabelo: '#4a2f1c' });
  // encostado no pilar da arcada, com o pe na parede
  AL('refem_menino_a', ENC[0], ENC[1], ENC[2], 'encostado_perna');
  // torcida na arquibancada da quadra (degraus de 0,45 m a partir de x 51,7; o 2o degrau e o assento, os pes no 1o)
  for (const [papel, y, anim, cab] of [['refem_menino_a', -27.5, 'torcendo_sentado'], ['refem_menina_b', -26.7, 'sentado_respirando', '#2b1d14'],
    ['refem_menina_a', -24.2, 'aplaudindo_sentado', '#5a3b22'], ['refem_menino_b', -23.4, 'torcendo_conversando'], ['refem_menino_a', -19.8, 'aplaudindo_sentado']])
    AL(papel, ARQ_X, y, OESTE, anim, { dy: ARQ_DY, apoio: .45, cabelo: cab });
  // turma 901 na sala 104 (carteiras em x 4,6 .. 11 / y 15,9 .. 18,3, de frente para o quadro a oeste); o Lucas e do treinamento
  for (const [papel, x, y, anim, cab] of [['refem_menino_b', 4.6, 17.1, 'escrevendo_sentado'], ['refem_menina_b', 7.8, 15.9, 'levantando_mao', '#2b1d14'],
    ['refem_menino_b', 9.4, 17.1, 'sentado_inquieto'], ['refem_menino_b', 7.8, 18.3, 'sentado_impaciente'], ['refem_menina_b', 11.0, 15.9, 'escrevendo_sentado', '#6b4526'],
    ['refem_menina_b', 4.6, 18.3, 'sentado_respirando', '#1c1410'], ['refem_menino_b', 11.0, 17.1, 'escrevendo_sentado']])
    AL(papel, x + CART_DX, y, OESTE, anim, { dy: CART_DY, abrigo: true, alt: 1.56, cabelo: cab });
  // professora passando pela galeria do predio
  pessoa('professora', 'Professora', 1.64, [[-16, 1.5], [16, 1.5]], { vel: .95, pausa: [4, 9], uniforme: false });


  /* ---------------- futebol na quadra ----------------
     O atacante conduz a bola, as vezes para e domina, e chuta no gol; o goleiro acompanha a bola, defende (e segura)
     ou toma o gol, e repoe com a mao para o atacante, que domina e recomeca. A bola tem fisica simples (rola, quica). */
  const atac = pessoas[5], gole = pessoas[6];
  const ZG = 34.3, XG = 42.25, RB = .11, CHAO_B = .239 + RB;     // linha do gol (cena web) e altura da bola na quadra
  const texBola = (() => {
    const cv = document.createElement('canvas'); cv.width = 256; cv.height = 128; const g = cv.getContext('2d');
    g.fillStyle = '#f4f4f0'; g.fillRect(0, 0, 256, 128); g.fillStyle = '#18191b';
    for (let i = 0; i < 12; i++) { const x = (i % 6) * 43 + (i < 6 ? 0 : 21), y = i < 6 ? 34 : 94; g.beginPath();
      for (let k = 0; k < 5; k++) { const a = k / 5 * Math.PI * 2 - Math.PI / 2; g.lineTo(x + 11 * Math.cos(a), y + 13 * Math.sin(a)); } g.fill(); }
    const t = new THREE.CanvasTexture(cv); t.colorSpace = THREE.SRGBColorSpace; return t;
  })();
  const bola = new THREE.Mesh(new THREE.SphereGeometry(RB, 18, 12), ilum(new THREE.MeshStandardMaterial({ map: texBola, roughness: .5 })));
  bola.position.set(XG, CHAO_B, 21.5); scene.add(bola);
  const J = { estado: 'conduz', t: 0, vel: new THREE.Vector3(), vy: 0, alvo: new THREE.Vector3(), reagiu: false, pega: false, recebe: new THREE.Vector3(), mira: new THREE.Vector3() };
  const JV = new THREE.Vector3(), JF = new THREE.Vector3(), EIXO = new THREE.Vector3(), GOL = new THREE.Vector3(XG, 0, ZG);
  const rnd = (a, b) => a + Math.random() * (b - a);
  const dur = (p, n) => p.n.userData.acoes?.[n]?.getClip().duration || 1;
  const anima = (p, n) => { if (p.n.userData.pose !== n) animar(p.n, n, 1e6, .2); };
  function virar(p, alvo, dt, k = 7) {
    JV.copy(alvo).sub(p.n.position); let d = Math.atan2(JV.x, JV.z) - p.n.rotation.y; d = Math.atan2(Math.sin(d), Math.cos(d)); p.n.rotation.y += d * Math.min(1, dt * k);
  }
  function andar(p, alvo, vel, dt) {                        // anda ate o alvo (no chao); devolve a distancia que falta
    JV.copy(alvo).sub(p.n.position); JV.y = 0; const L = JV.length();
    if (L > .05) { p.n.position.addScaledVector(JV.normalize(), Math.min(L, vel * dt)); pisar(p.n); virar(p, alvo, dt); }
    return L;
  }
  const frente = p => JF.set(Math.sin(p.n.rotation.y), 0, Math.cos(p.n.rotation.y));
  function novoAlvo() { J.alvo.set(rnd(39, 45.5), 0, rnd(23, 28.5)); }
  function lancar(destino, vel, vy) { JV.copy(destino).sub(bola.position); JV.y = 0; J.vel.copy(JV.normalize().multiplyScalar(vel)); J.vy = vy; }
  function rolar(v, dt) { const s = Math.hypot(v.x, v.z); if (s > .01) { EIXO.set(v.z, 0, -v.x).normalize(); bola.rotateOnWorldAxis(EIXO, s * dt / RB); } }
  function fisica(dt) {
    bola.position.addScaledVector(J.vel, dt);
    J.vy -= 9.8 * dt; bola.position.y += J.vy * dt;
    if (bola.position.y < CHAO_B) { bola.position.y = CHAO_B; J.vy = Math.abs(J.vy) > 1.2 ? -J.vy * .45 : 0; J.vel.multiplyScalar(1 - Math.min(1, 1.1 * dt)); }
    const b = bola.position;                                   // laterais e fundo da quadra
    if (b.x < 35.6 || b.x > 48.9) { b.x = THREE.MathUtils.clamp(b.x, 35.6, 48.9); J.vel.x *= -.5; }
    if (b.z < 13) { b.z = 13; J.vel.z *= -.5; }
    if (b.z > ZG + 1.1) { b.z = ZG + 1.1; J.vel.multiplyScalar(.15); }       // rede do gol
    rolar(J.vel, dt);
  }
  function naFrente(p, d = .45) { frente(p); bola.position.set(p.n.position.x + JF.x * d, CHAO_B, p.n.position.z + JF.z * d); }
  function jogo(dt) {
    J.t += dt; const t = J.t;
    const ir = e => { J.estado = e; J.t = 0; };
    // goleiro: acompanha a bola de lado, no gol (salvo quando segura, repoe ou busca a bola na rede)
    if (!['segura', 'repoe', 'gol'].includes(J.estado)) {
      const gx = THREE.MathUtils.clamp(bola.position.x, XG - 1.4, XG + 1.4);
      gole.n.position.x += (gx - gole.n.position.x) * Math.min(1, dt * 2.2); gole.n.position.z = ZG - .1; pisar(gole.n);
      virar(gole, bola.position, dt, 5);
    }
    switch (J.estado) {
      case 'conduz': {                                        // atacante conduz a bola ate o ponto
        anima(atac, 'fut_trote'); if (gole.n.userData.pose !== 'gol_pega' || t > 1.5) anima(gole, 'gol_parado');
        const L = andar(atac, J.alvo, 2.1, dt); naFrente(atac); rolar(JV.copy(frente(atac)).multiplyScalar(2.1), dt);
        if (L < .35 || t > 4.5) ir(Math.random() < .3 ? 'domina' : 'mira');
        break; }
      case 'domina':                                          // para e domina a bola
        anima(atac, 'fut_dominar'); virar(atac, GOL, dt, 3); naFrente(atac, .32);
        if (t > Math.min(2.6, dur(atac, 'fut_dominar'))) ir('mira');
        break;
      case 'mira':                                            // ajeita o corpo para o gol e chuta
        if (t === dt || t < dt * 1.5) J.mira.set(XG + rnd(-1.3, 1.3), 0, ZG + .8);
        anima(atac, 'fut_parado'); virar(atac, J.mira, dt, 10); naFrente(atac);
        if (t > .35) { anima(atac, 'fut_chute'); ir('chute'); }
        break;
      case 'chute':
        naFrente(atac, .45 + t * .4);
        if (t > dur(atac, 'fut_chute') * .45) {
          lancar(J.mira, rnd(10, 13), rnd(.5, 3.2)); J.reagiu = false; J.pega = Math.random() < .62;
          J.recebe.set(rnd(39.5, 45), 0, rnd(21, 25)); ir('voo');
        }
        break;
      case 'voo': {
        fisica(dt);
        if (t > .4) { if (andar(atac, J.recebe, 1.6, dt) > .3) anima(atac, 'fut_trote'); else { anima(atac, 'fut_parado'); virar(atac, bola.position, dt, 4); } }
        if (!J.reagiu && ZG - bola.position.z < 4) { J.reagiu = true; anima(gole, 'gol_pega'); }
        JV.copy(bola.position).sub(gole.n.position); JV.y = 0;
        if (J.pega && JV.length() < 1.1 && bola.position.y < 1.9) { ir('segura'); break; }
        if (bola.position.z > ZG + .35) { ir('gol'); break; }
        if (Math.hypot(J.vel.x, J.vel.z) < .3 && bola.position.y <= CHAO_B + .01) { ir('busca'); }
        break; }
      case 'gol':                                             // bola na rede: o goleiro vai buscar
        fisica(dt);
        if (andar(atac, J.recebe, 1.6, dt) < .3) { anima(atac, 'fut_parado'); virar(atac, gole.n.position, dt, 3); } else anima(atac, 'fut_trote');
        if (t < 1.2) anima(gole, 'gol_parado');
        else { anima(gole, 'fut_trote'); if (andar(gole, bola.position, 1.4, dt) < .55) ir('segura'); }
        break;
      case 'busca':                                           // bola parou longe: o atacante busca e recomeca
        anima(atac, 'fut_trote'); if (andar(atac, bola.position, 2.2, dt) < .5) { novoAlvo(); ir('conduz'); }
        break;
      case 'segura': {                                        // goleiro com a bola nas maos, volta para o gol
        J.vel.set(0, 0, 0); J.vy = 0; frente(gole);
        bola.position.set(gole.n.position.x + JF.x * .28, gole.n.position.y + 1.0, gole.n.position.z + JF.z * .28);
        const longe = andar(gole, JV.set(gole.n.position.x, 0, ZG - .1), 1.2, dt);
        anima(gole, longe > .2 ? 'fut_trote' : 'gol_parado'); virar(gole, atac.n.position, dt, 4);
        if (andar(atac, J.recebe, 1.6, dt) < .3) { anima(atac, 'fut_parado'); virar(atac, gole.n.position, dt, 4); } else anima(atac, 'fut_trote');
        if (t > 1.6 && longe < .2) { anima(gole, 'gol_repoe'); ir('repoe'); }
        break; }
      case 'repoe':                                           // reposicao com a mao para o atacante
        frente(gole); bola.position.set(gole.n.position.x + JF.x * .25, gole.n.position.y + 1.0 + Math.min(.6, t), gole.n.position.z + JF.z * .25);
        if (t > dur(gole, 'gol_repoe') * .5) { lancar(atac.n.position, rnd(7.5, 9), 3.2); ir('volta'); }
        break;
      case 'volta': {                                         // a bola volta; o atacante domina
        fisica(dt); if (t > 1) anima(gole, 'gol_parado');
        JV.copy(bola.position).sub(atac.n.position); JV.y = 0; const L = JV.length();
        if (bola.position.y < .9 && L > .6) { anima(atac, 'fut_trote'); andar(atac, bola.position, 2.0, dt); }
        else if (L >= .6) { anima(atac, 'fut_parado'); virar(atac, bola.position, dt, 5); }
        if (L < .6 && bola.position.y < .9) { anima(atac, 'fut_receber'); J.vel.set(0, 0, 0); J.vy = 0; ir('recebe'); }
        if (t > 6) ir('busca');
        break; }
      case 'recebe':
        naFrente(atac, .4);
        if (t > Math.min(1.1, dur(atac, 'fut_receber'))) { novoAlvo(); ir('conduz'); }
        break;
    }
  }
  function resetJogo() { J.estado = 'conduz'; J.t = 0; J.vel.set(0, 0, 0); J.vy = 0; novoAlvo(); bola.position.set(XG, CHAO_B, 21.5); }
  novoAlvo();

  const V = new THREE.Vector3();
  let visivel = true, modo = 'normal';
  function mostrar(v) { if (v === visivel) return; visivel = v; for (const p of pessoas) p.n.visible = v && !p.fora; }

  /* ---------------- missao Sala 201: o patio no inicio da crise ----------------
     criseInicio(): todos no patio, parados. disparo(): gritos de criancas no 1o andar (sem tiro); quem anda ou joga na quadra sai correndo
     pelo portao da frente; os outros se agacham com medo. evacuar(): quando o policial manda tirar o patio (pela diretora),
     os que ficaram correm para os pilotis do lado oeste, longe da rampa. Ninguem e ferido. */
  const CORREM = [0, 1, 2, 5, 6];
  const saidaFrente = p => {
    const x = p.n.position.x, y = -p.n.position.z, r = [];
    if (x > 34) r.push([35.5, y]);                               // sai da quadra pela lateral (o alambrado fica nas pontas)
    if (x < -5) r.push([-6, -17]); else if (x > 5) r.push(y < -24 ? [8, -26] : [8, -20]);
    return [...r, [2.5, -30], [2.5, -37.8], [1.5, -48]].map(([a, b]) => B(a, b));
  };
  function reset() {
    for (const p of pessoas) {
      p.fuga = null; p.fora = false; p.n.visible = visivel; p.n.position.copy(p.rota[0]); pisar(p.n); p.n.position.y += p.dy; p.i = 1; p.espera = Math.random() * 2;
      if (p.fixo) p.n.rotation.y = p.fixo.giro;
      animar(p.n, p.fixo?.anim || 'parada', 1e6, .2);
    }
  }
  function criseInicio() { modo = 'crise'; visivel = true; reset(); resetJogo(); }
  function disparo() {
    if (modo !== 'crise') return;
    pessoas.forEach((p, k) => {
      if (p.fora || p.fuga) return;
      if (p.dy) { pisar(p.n); p.n.position.y += p.apoio; }          // levanta do banco/degrau
      if (CORREM.includes(k)) {
        p.fuga = saidaFrente(p); p.velF = 3.1 + Math.random() * .7;
        if (p.n.userData.acoes?.correndo) p.n.userData.acoes.correndo.timeScale = 1;
        setTimeout(() => animar(p.n, 'correndo', 1e6, .15), Math.random() * 500);
      } else {
        const a = p.n.userData.acoes?.agachado ? 'agachado' : 'nervoso';
        setTimeout(() => { p.n.userData.base = a; animar(p.n, a, 1e6, .25); }, 200 + Math.random() * 700);
      }
    });
  }
  function evacuar() {
    if (modo !== 'crise') return;
    for (const p of pessoas) {
      if (p.fora || p.fuga || p.abrigo) continue;          // a turma da sala 104 fica abrigada na sala
      const y = -p.n.position.z;
      p.fuga = [[-34, y > -2 ? 1.5 : y], [-34, 12]].map(([a, b]) => B(a, b)); p.velF = 2.8 + Math.random() * .5;
      animar(p.n, 'correndo', 1e6, .2);
    }
  }
  function normal() { if (modo === 'normal') return; modo = 'normal'; reset(); resetJogo(); }
  function fugir(p, dt) {                                        // segue a rota de fuga e some ao chegar
    const alvo = p.fuga[0]; V.copy(alvo).sub(p.n.position); V.y = 0;
    const L = V.length();
    if (L < .3) { p.fuga.shift(); if (!p.fuga.length) { p.fuga = null; p.fora = true; p.n.visible = false; } return; }
    p.n.position.addScaledVector(V.normalize(), Math.min(L, p.velF * dt)); pisar(p.n);
    let d = Math.atan2(V.x, V.z) - p.n.rotation.y; d = Math.atan2(Math.sin(d), Math.cos(d));
    p.n.rotation.y += d * Math.min(1, dt * 8);
  }

  // menino dos mastros: cumprimenta o policial quando ele chega perto (voz ElevenLabs + boca pelo volume da fala)
  const FALA_MENINO = 'Oi, policial! Veio visitar a escola? A diretora tá lá dentro, na secretaria. Eu vou ali jogar bola com o pessoal, tá bom?';
  const PJ = new THREE.Vector3(); let menDepois = 0;
  function falaMenino(dt, t) {
    const n = menino.n, u = n.userData; if (!n.visible) return;
    camera.getWorldPosition(PJ); const d = Math.hypot(PJ.x - n.position.x, PJ.z - n.position.z);
    if (!u.fala && d < 2.6 && t > menDepois && window.__som?.tem('fala_menino_mastro')) {
      const seg = window.__som.duracao('fala_menino_mastro') || 7;
      const med = window.__som.tocar('fala_menino_mastro', n.position.clone().setY(n.position.y + 1.35), true);
      u.fala = { medidor: typeof med === 'function' ? med : null, sintetica: typeof med !== 'function', ate: t + seg * 1000 };
      H.legenda?.('Aluno', FALA_MENINO, seg + .6); menDepois = t + seg * 1000 + 45000;      // nao repete logo em seguida
    }
    let giro = menino.fixo.giro;                                   // vira o corpo para o policial enquanto fala
    if (u.fala) giro = Math.atan2(PJ.x - n.position.x, PJ.z - n.position.z);
    let dg = giro - n.rotation.y; dg = Math.atan2(Math.sin(dg), Math.cos(dg)); n.rotation.y += dg * Math.min(1, dt * 3);
    H.animarRosto?.(n, dt, t); H.olharNPC?.(n, dt, PJ);
  }
  function quadro(dt) {
    const t = performance.now();
    for (const f of ventiladores) {
      f.helice.rotation.x -= f.vel * dt;
      f.osc.rotation.y = Math.sin(t / 1000 * .45 + f.fase) * .6;
    }
    if (t > proxPisca) { piscaAte = t + 250 + Math.random() * 900; proxPisca = t + 4000 + Math.random() * 9000; }
    const off = t < piscaAte && Math.sin(t * .09) * Math.sin(t * .023) > -.1;
    mTubo.color.copy(off ? COR_OFF : COR_ON);
    bola.visible = visivel && modo === 'normal';
    if (corda) corda.m.visible = bola.visible;
    if (!visivel) return;
    if (modo === 'crise') {
      for (const p of pessoas) { if (p.fora) continue; p.n.userData.mixer?.update(dt); if (p.fuga) fugir(p, dt); }
      return;
    }
    jogo(dt);
    if (corda) corda.atualizar();
    for (const p of pessoas) {
      p.n.userData.mixer?.update(dt);
      if (p.fixo || p.rota.length < 2) continue;
      if (p.espera > 0) { p.espera -= dt; if (p.espera <= 0) animar(p.n, p.anim, 1e6, .3); continue; }
      const alvo = p.rota[p.i]; V.copy(alvo).sub(p.n.position); V.y = 0;
      const L = V.length();
      if (L < .15) {
        p.i = (p.i + 1) % p.rota.length; p.espera = THREE.MathUtils.randFloat(...p.pausa);
        animar(p.n, 'parada', 1e6, .35); continue;
      }
      p.n.position.addScaledVector(V.normalize(), Math.min(L, p.vel * dt)); pisar(p.n);
      let d = Math.atan2(V.x, V.z) - p.n.rotation.y; d = Math.atan2(Math.sin(d), Math.cos(d));
      p.n.rotation.y += d * Math.min(1, dt * 6);
    }
    falaMenino(dt, performance.now());             // depois do mixer: cabeca e boca por cima da animacao
  }
  const api = { J, bola, quadro, mostrar, criseInicio, disparo, evacuar, normal, emCrise: () => modo === 'crise' };
  window.__vida = { ...api, pessoas, ventiladores };
  return api;
}

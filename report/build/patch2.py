p='restructure.py'; s=open(p,encoding='utf-8').read()
def sub(a,b,n=1):
    global s
    assert s.count(a)>=1,a
    s=s.replace(a,b,n)

sub("# ---------- chapter 1 ----------", '''# ---------- corrections checked against the papers ----------
def retail(i, marker, new):
    """replace a paragraph's text from `marker` onwards, keeping earlier formatting"""
    pos = txt(B[i]).index(marker); seen = 0; done = False
    for t in B[i].iter(W + 't'):
        x = t.text or ''
        if done: t.text = ''
        elif seen + len(x) > pos:
            t.text = x[:pos - seen] + new; done = True
            t.set('{http://www.w3.org/XML/1998/namespace}space', 'preserve')
        seen += len(x)
retail(290, 'study path planning', 'study path optimisation for a mobile robot in a simulated warehouse. They compare two basic tabular reinforcement learning algorithms, Q-learning and Dyna-Q, on path search time and final path length, report that neither was satisfactory on both measures, and then improve Q-learning, among other changes by adjusting the reward dynamically around the target. The work shows that a warehouse grid is a natural setting for reinforcement learning, but a tabular method has to learn again when the map or the goal changes, which motivates the neural network policy used in the present project.')
retail(291, 'apply PPO to path', 'address the case where the overall layout of the environment is known but the positions of obstacles are not. They combine two methods: A* computes a global path over the known layout, and a PPO policy uses local information near that path to react to obstacles. The paper supports the use of PPO in this project and raises a related question that Chapter 5 measures directly: how does a learned policy compare with a classical planner that replans at every step when the world is moving?')
retail(294, 'address the assignment', 'study real-time task planning in which racks are assigned to orders as they arrive and robots carry the racks to workstations. They optimise order assignment and path planning jointly, model order selection as a partially observable Markov decision process solved with the QMIX algorithm, and plan paths with an improved THETA* method that accounts for congestion. In this project task assignment is deliberately kept classical (nearest free robot, with urgent orders first) so that the learned part of the system is only the driving, and the effect of priorities is measured in Section 4.3.7.')
retail(296, 'discusses how robots', 'proposes a warehouse management and handling framework that uses neural networks enhanced by a bull optimisation method to improve collision-free scheduling and routing, with order batching, multi-agent coordination and adaptive path planning. The article reports gains in order completion time and on-time delivery on its own benchmarks. It shows that collisions, task scheduling and adaptability remain open problems in robotic warehouses, which are problems the fleet part of this project also meets.')
for t in B[307].iter(W + 't'):
    for a, b in (('Q-learning on a warehouse grid', 'Q-learning and Dyna-Q on a warehouse grid'), ('PPO with moving obstacles', 'A* global path combined with PPO'), ('Basis for PPO; the moving-traffic comparison tests its claim', 'Basis for PPO; compared here with a replanning A*'), ('Real-time order-picking task planning', 'Joint order assignment and path planning')):
        if t.text and a in t.text: t.text = t.text.replace(a, b)
retail(293, 'jams that', 'jams that Section 4.3.6 had to find and fix on the Live floor.') if 'jams that' in txt(B[293]) else None
for t in B[362].iter(W + 't'):
    if t.text == '8.x': t.text = '9.1.1'
assert any('9.1.1' == t.text for t in B[362].iter(W + 't'))
numbered = B[724].find(f'{W}pPr/{W}numPr/{W}numId').get(W + 'val')
for e in O(270, 276):
    n = e.find(f'{W}pPr/{W}numPr/{W}numId')
    if n is not None: n.set(W + 'val', numbered)

# ---------- chapter 1 ----------''')

sub("""assert not any(re.search(r'Chapters?""", """done = set()
for e in out:
    for t in e.iter(W + 't'):
        for a, b in (('jams that Chapter 5', 'jams that Section 4.3.6'), ('Chapter 5 describes the design used here', 'Section 3.5.5 describes the design used here')):
            if t.text and a in t.text: t.text = t.text.replace(a, b); done.add(a)
    for a, b in (('jams that Chapter 5', 'jams that Section 4.3.6'), ('Chapter 5 describes the design used here', 'Section 3.5.5 describes the design used here')):
        if a in txt(e): settext(e, txt(e).replace(a, b)); done.add(a)
assert len(done) == 2, done
assert not any(re.search(r'Chapters?""")

# contents and lists as bordered tables, as in the template
start = s.index("def entry(text, bm, ind=0"); end = s.index("for k, no, cap, bm, capel in caps:\n    if k == 'Fig':")
s = s[:start] + '''BD = ''.join(f'<w:{x} w:val="single" w:sz="4" w:space="0" w:color="000000"/>' for x in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'))
def tc(w, inner, jc='left', head=False, ind=0):
    fill = '<w:shd w:val="clear" w:color="auto" w:fill="D9E2F3"/>' if head else ''
    return f'<w:tc><w:tcPr><w:tcW w:w="{w}" w:type="dxa"/>{fill}<w:vAlign w:val="center"/></w:tcPr><w:p><w:pPr><w:spacing w:before="30" w:after="30"/><w:ind w:left="{ind}"/><w:jc w:val="{jc}"/></w:pPr>{inner}</w:p></w:tc>'
def pref(bm):
    return f'<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText xml:space="preserve"> PAGEREF {bm} \\\\h </w:instrText></w:r><w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:t>1</w:t></w:r><w:r><w:fldChar w:fldCharType="end"/></w:r>'
def table(widths, header, rows):
    g = ''.join(f'<w:gridCol w:w="{w}"/>' for w in widths)
    h = '<w:tr><w:trPr><w:tblHeader/></w:trPr>' + ''.join(tc(w, run(t, True), 'center', True) for w, t in zip(widths, header)) + '</w:tr>'
    body_ = ''.join('<w:tr><w:trPr><w:cantSplit/></w:trPr>' + ''.join(tc(w, c[0], c[1], False, c[2]) for w, c in zip(widths, r)) + '</w:tr>' for r in rows)
    return X(f'<w:tbl><w:tblPr><w:tblW w:w="8640" w:type="dxa"/><w:tblBorders>{BD}</w:tblBorders><w:tblLayout w:type="fixed"/></w:tblPr><w:tblGrid>{g}</w:tblGrid>{h}{body_}</w:tbl>')
toc_t, _ = title('TABLE OF CONTENTS')
lof_t, lofb = title('LIST OF FIGURES')
lot_t, lotb = title('LIST OF TABLES')
ac_t, acb = title('LIST OF ACRONYMS')
items = [(1, 'Abstract', abm), (1, 'List of Figures', lofb), (1, 'List of Tables', lotb), (1, 'List of Acronyms', acb)] + TOC
f(toc_t, table([7340, 1300], ['CONTENTS', 'PAGE NO.'], [[(run(t, l == 1), 'left', {1: 0, 2: 300, 3: 640}[l]), (pref(bm), 'center', 0)] for l, t, bm in items]))
for heading, kind, label in ((lof_t, 'Fig', 'Figure No.'), (lot_t, 'Table', 'Table No.')):
    pre = 'Fig. ' if kind == 'Fig' else 'Table '
    f(heading, table([1700, 5640, 1300], [label, 'Title / Caption', 'Page No.'], [[(run(pre + no), 'center', 0), (run(cap), 'left', 0), (pref(bm), 'center', 0)] for k, no, cap, bm, _ in caps if k == kind]))
''' + s[end:]

sub("for s in sects:\n    m = s.find(W + 'pgMar')", "for s in sects:\n    for x in s.findall(W + 'pgBorders'): s.remove(x)\n    m = s.find(W + 'pgMar')")
open(p,'w',encoding='utf-8').write(s)

import zipfile, re, copy
from lxml import etree
from xml.sax.saxutils import escape

SRC = 'L:/Major_Project/Project_Report/MP_Report_Warehouse_RL.docx'
OUT = 'L:/Major_Project/Project_Report/ECE_format/Project_Report.docx'
DEPT = 'Computer Science and Engineering'
TITLE = 'AI-Based Warehouse Automation System Using Reinforcement Learning for Intelligent Robot Navigation'
STU = [('Goutam A Iti', '2BA23CS035'), ('Prerana C Patil', '2BA23CS073'), ('Srushti Bingikoppad', '2BA23CS109')]
GUIDE = 'Prof. Jyoti M. Hurakadli'
GUIDE_DESIG = 'Associate Professor'
W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
NS = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
      'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"')
zin = zipfile.ZipFile(SRC)
root = etree.fromstring(zin.read('word/document.xml'))
body = root.find(W + 'body')
B = list(body)

def X(s): return etree.fromstring(f'<root {NS}>{s}</root>')[:]
def txt(e): return ''.join(t.text or '' for t in e.iter(W + 't'))
def settext(e, new):
    ts = list(e.iter(W + 't'))
    ts[0].text = new
    ts[0].set('{http://www.w3.org/XML/1998/namespace}space', 'preserve')
    for t in ts[1:]: t.text = ''
def O(a, b=None): return B[a:(a if b is None else b) + 1]

def run(t, b=False, sz=None, i=False):
    pr = ('<w:b/><w:bCs/>' if b else '') + ('<w:i/>' if i else '') + (f'<w:sz w:val="{sz}"/><w:szCs w:val="{sz}"/>' if sz else '')
    return f'<w:r><w:rPr>{pr}</w:rPr><w:t xml:space="preserve">{escape(t)}</w:t></w:r>'
def para(t, b=False, sz=None, jc='both', after=160, before=0, line=360):
    return X(f'<w:p><w:pPr><w:spacing w:before="{before}" w:after="{after}" w:line="{line}" w:lineRule="auto"/><w:jc w:val="{jc}"/></w:pPr>{run(t, b, sz)}</w:p>')
def P(t): return para(t)
def PM(parts, jc='both', after=160, line=360):
    """paragraph from (text, bold) pieces"""
    return X(f'<w:p><w:pPr><w:spacing w:after="{after}" w:line="{line}" w:lineRule="auto"/><w:jc w:val="{jc}"/></w:pPr>' + ''.join(run(t, b) for t, b in parts) + '</w:p>')
def C(t, **k):
    k.setdefault('jc', 'center'); k.setdefault('line', 276)
    return para(t, **k)
def PB(): return X('<w:p><w:r><w:br w:type="page"/></w:r></w:p>')
def BUL(items):
    return [X(f'<w:p><w:pPr><w:pStyle w:val="ListParagraph"/><w:numPr><w:ilvl w:val="0"/><w:numId w:val="2"/></w:numPr><w:spacing w:after="80" w:line="360" w:lineRule="auto"/><w:jc w:val="both"/></w:pPr>{run(t)}</w:p>')[0] for t in items]

BM = [5000]
TOC = []
def mark(p):
    """wrap an existing paragraph in a fresh bookmark and return its name"""
    BM[0] += 1
    name = f'tm{BM[0]}'
    p.insert(1, X(f'<w:bookmarkStart w:id="{BM[0]}" w:name="{name}"/>')[0])
    p.append(X(f'<w:bookmarkEnd w:id="{BM[0]}"/>')[0])
    return name
def head(text, level):
    size = {2: 28, 3: 24}[level]
    p = X(f'<w:p><w:pPr><w:keepNext/><w:spacing w:before="240" w:after="140" w:line="300" w:lineRule="auto"/><w:outlineLvl w:val="{level - 1}"/></w:pPr>{run(text, True, size)}</w:p>')
    TOC.append((level, text, mark(p[0])))
    return p
def title(t, level=None, label=None):
    p = X(f'<w:p><w:pPr><w:pageBreakBefore/><w:spacing w:after="360"/><w:jc w:val="center"/><w:outlineLvl w:val="0"/></w:pPr>{run(t, True, 32)}</w:p>')
    name = mark(p[0])
    if level: TOC.append((level, label or t, name))
    return p, name

out = []
def add(*parts):
    for p in parts: out.extend(list(p))
def chapter(no, name):
    # as in the sample report: "CHAPTER N" bold on the left, the title bold and centred on the next line
    p = X(f'<w:p><w:pPr><w:keepNext/><w:pageBreakBefore/><w:spacing w:after="240"/><w:outlineLvl w:val="0"/></w:pPr>{run(f"CHAPTER {no}", True, 32)}</w:p>')
    TOC.append((1, f'CHAPTER {no}: {name}', mark(p[0])))
    add(p, X(f'<w:p><w:pPr><w:spacing w:after="360"/><w:jc w:val="center"/></w:pPr>{run(name, True, 32)}</w:p>'))
def sec(t, *parts): add(head(t, 2), *parts)
def sub(t, *parts): add(head(t, 3), *parts)

# ---------- corrections checked against the papers ----------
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
for t in B[362].iter(W + 't'):
    if t.text == '8.x': t.text = '9.1.1'
assert any('9.1.1' == t.text for t in B[362].iter(W + 't'))
numbered = B[724].find(f'{W}pPr/{W}numPr/{W}numId').get(W + 'val')
# The objectives get their own list (numId OBJ_NUM, same look as B[724]'s list),
# so the Threats to Validity list in Chapter 5 starts again at 1 (fixed 2026-12-15).
OBJ_NUM = '90'
for e in O(270, 276):
    n = e.find(f'{W}pPr/{W}numPr/{W}numId')
    if n is not None: n.set(W + 'val', OBJ_NUM)

# ---------- chapter 1 ----------
chapter(1, 'INTRODUCTION')
sec('1.1 Background', O(247, 248), O(250, 254), O(256, 266))
sec('1.2 Problem Statement', O(268))
sec('1.3 Need for the Project',
    P('A warehouse operator who plans to use mobile robots has to fix the number of robots, the battery size, the charger positions and the floor layout before the hardware is bought. A wrong choice shows up only in operation, as jams in aisles, robots that run flat or orders that wait. A simulation lets these choices be tried first, at the cost of computer time only.'),
    P('The project is meant to help three groups: warehouse planners who want to try a layout and a fleet size before spending money, students and researchers who need a small and explainable test bed for reinforcement learning, and readers of research claims who want a learned controller and a classical planner compared on exactly the same episodes.'))
sec('1.4 Objectives', O(270, 276))
sec('1.5 Scope of the Project',
    P('The following are included in the project:'),
    BUL(['A grid-based warehouse simulation with shelves, pickup points, packing stations, charging stations, a battery model and moving obstacles.',
         'Single-robot control by PPO, DQN, A*, breadth-first search and Dijkstra, and multi-robot control including policies trained with IPPO and MAPPO.',
         'A backend API, a website for testing a plan and reading results, and a local page for watching a policy being trained.']),
    P('The following are excluded:'),
    BUL(['Physical robots, sensors, motors, embedded controllers and any other hardware.',
         'Continuous motion, localisation errors, communication delays and mechanical behaviour.',
         'Validation against logs or measurements from a real warehouse.']))
sec('1.6 Applications', O(278, 282))
sec('1.7 Organization of the Report',
    P('Chapter 1 introduces the problem, the objectives and the scope. Chapter 2 reviews the existing work. Chapter 3 presents the proposed system, its block diagram, requirements, architecture, methodology and algorithms. Chapter 4 describes the implementation, the simulation setup and the testing procedure. Chapter 5 presents and discusses the results. Chapter 6 gives the conclusion, the limitations and the future scope. The references and the appendices follow.'))

# ---------- chapter 2 ----------
chapter(2, 'LITERATURE SURVEY')
sec('2.1 Introduction', O(289),
    P('The works are presented by the question they help to answer: how warehouse robots are organised, how a single robot plans or learns a path, and how several robots learn to share a floor. Original publications are cited for the algorithms that the project implements.'))
sec('2.2 Review of Existing Work', O(290, 303))
sec('2.3 Comparative Analysis', O(305, 308))
sec('2.4 Research Gap and Motivation', O(310))
sec('2.5 Summary', P('The literature shows that both tabular and deep reinforcement learning have been used for robot path planning, that fleets raise problems of conflict, task assignment and battery management, and that PPO, DQN, IPPO and MAPPO are established methods. The gap taken up here is a paired and repeatable comparison with strong classical baselines, presented through a tool that a non-specialist can use.'))

# ---------- chapter 3 ----------
chapter(3, 'PROPOSED WORK')
sec('3.1 Proposed System Overview',
    P('The proposed system is a software warehouse in which robots can be driven either by classical route planning or by a learned policy, and measured in the same way in both cases. A scenario file fixes the floor, the battery, the tasks and the traffic. The simulation engine advances the warehouse one step at a time. A controller reads the state and chooses a move for each robot. The analytics module records each episode, the backend serves the simulation over HTTP, and the website shows it to the user. Section 3.2 gives the block diagram and Section 3.5 describes the architecture in detail.'))
sec('3.2 Block Diagram', O(368, 380))
sec('3.3 Hardware Requirements',
    P('The project is software only, so no sensors, actuators, microcontrollers or circuit boards are required. The only hardware is the computer used for development and experiments, listed in Table 3.2.'),
    O(357, 359))
sec('3.4 Software Requirements', O(361, 363))
sub('3.4.1 Functional Requirements', O(352, 355))
sub('3.4.2 Non-Functional Requirements', O(315, 350))
sec('3.5 System Architecture')
sub('3.5.1 Data Flow of an Experiment', O(382, 385))
sub('3.5.2 Use Case Diagram', O(387, 389))
sub('3.5.3 Sequence Diagram', O(391, 393))
sub('3.5.4 Design Decisions', O(395, 401))
sub('3.5.5 Multi-Agent Architecture', O(588, 597))
sub('3.5.6 Live Training Architecture', O(746, 751))
sec('3.6 Methodology and Working Principle',
    P('The work was carried out in five steps: build a seeded and reproducible warehouse; state navigation as a Markov decision process; train the learned controllers; run every controller on the same paired episodes; and extend the single robot to a fleet. The following subsections describe the simulation and the learning formulation that the later steps depend on.'))
sub('3.6.1 The Warehouse Simulation', O(405, 412))
sub('3.6.2 The Markov Decision Process', O(414, 420))
sub('3.6.3 Observation Vector', O(422, 425))
sub('3.6.4 Action Space', O(427))
sub('3.6.5 Reward Function', O(429, 434))
sub('3.6.6 Potential-Based Shaping and Its Traps', O(436, 441))

def eq(t, no):
    return X(f'<w:p><w:pPr><w:tabs><w:tab w:val="center" w:pos="4320"/><w:tab w:val="right" w:pos="8640"/></w:tabs><w:spacing w:before="80" w:after="160"/></w:pPr><w:r><w:tab/></w:r>{run(t, i=True)}<w:r><w:tab/><w:t>({no})</w:t></w:r></w:p>')
sec('3.7 Design Calculations and Algorithms',
    P('The main relations used in the design are collected here. The return that a learner maximises from step t, with discount factor γ, is given by Equation (3.1).'),
    eq('G(t) = r(t+1) + γ r(t+2) + γ² r(t+3) + …', '3.1'),
    P('The progress term of the reward is a potential-based shaping term, given by Equation (3.2), where Φ(s) is the negative shortest-path distance from the robot to its current target, w is the progress weight and γs is the shaping discount, which is 1.0 in the default scenario.'),
    eq('F(s, s′) = w × (γs Φ(s′) − Φ(s))', '3.2'),
    P('A* ranks the cells to be expanded by Equation (3.3), where g(n) is the cost already paid and h(n) is the Manhattan distance to the goal.'),
    eq('f(n) = g(n) + h(n)', '3.3'),
    P('PPO limits each policy update with the clipped objective of Equation (3.4) [13], where ρ is the ratio of the new to the old action probability, A is the estimated advantage and ε is the clipping range.'),
    eq('L = E[ min(ρ A, clip(ρ, 1 − ε, 1 + ε) A) ]', '3.4'),
    P('DQN learns the value of each action towards the target of Equation (3.5) [12], where θ⁻ are the weights of the target network.'),
    eq('y = r + γ max Q(s′, a′; θ⁻)', '3.5'),
    P('Path efficiency is defined only for successful episodes, as in Equation (3.6). The evaluation reports each mean over n episodes with a 95% confidence half-width computed from the sample standard deviation s, as in Equation (3.7).'),
    eq('efficiency = optimal path length / path length driven', '3.6'),
    eq('CI = 1.96 × s / √n', '3.7'))
sub('3.7.1 Algorithms Used', O(443, 451))
sub('3.7.2 Search Algorithms on a Grid', O(453, 458))
sub('3.7.3 Policy Gradients and Proximal Policy Optimisation', O(460, 468))
sub('3.7.4 Deep Q-Networks', O(470, 471))
sub('3.7.5 Learning with Several Robots', O(473, 474))
sub('3.7.6 Reward Hacking and the Checks Used', O(476, 481))
sec('3.8 Summary', P('This chapter presented the proposed system as a set of modules around one simulation engine, listed what is needed to run it, and stated the learning problem through its observation, actions and reward. The same engine and metrics serve the learned and the classical controllers, which is what makes the comparison in Chapter 5 a paired one.'))

# ---------- chapter 4 ----------
chapter(4, 'IMPLEMENTATION AND SIMULATION')
sec('4.1 Implementation and Simulation Setup', O(632, 637))
sub('4.1.1 Project Structure', O(639, 641))
sec('4.2 Hardware Implementation',
    P('No hardware was built or interfaced in this project, so there are no connections, schematics or PCB layouts to report. The robots, batteries, chargers and shelves exist only as states inside the simulation engine. A move costs energy and one time step, a charger restores charge, and a wall, shelf or obstacle stops a move. These rules are a simplification of the physical behaviour of a robot, which is why every result in this report is stated as a simulation result.'))
sec('4.3 Software Implementation', P('This section describes the simulation engine and its configuration, the training and evaluation commands, the API, the fleet, the website and the live training feature.'))
sub('4.3.1 Walking Through One Simulation Step', O(682, 691))
sub('4.3.2 Scenario Configuration', O(700, 705))
sub('4.3.3 Training and Evaluation Commands', O(648, 657))
sub('4.3.4 Backend API', O(643, 646))
sub('4.3.5 The Live Floor', O(559, 562))
sub('4.3.6 Making the Fleet Reliable', O(564, 569))
sub('4.3.7 Order Priorities', O(571, 574))
sub('4.3.8 One-Way Lanes', O(576, 580))
sub('4.3.9 Multi-Agent Training', O(599, 601))
sub('4.3.10 The Website', O(659, 680))
sub('4.3.11 What a Run Leaves on Disk', O(693, 698))
# the old report's "10.2 Requirements" heading sits inside this range: keep it as a plain bold label
settext(B[739], 'Requirements')
for s in B[739].iter(W + 'sz'): s.set(W + 'val', '24')
for s in B[739].iter(W + 'szCs'): s.set(W + 'val', '24')
sub('4.3.12 Live Training Visualisation', O(737, 744), O(753, 757), O(759, 761))
sec('4.4 Integration',
    P('There is no hardware to integrate, so integration means joining the software modules. The simulation engine is the centre of the system: the Gymnasium environment wraps it for learning, the classical controllers call it directly, and the fleet engine is built beside it for several robots. The analytics module records episodes in one format. The FastAPI backend loads the trained models and exposes the engine through HTTP routes, and the React website calls those routes or, when no backend is running, replays episodes recorded earlier. A test file that freezes the single-robot behaviour guards the join between the single-robot and fleet code, so that adding the fleet could not silently change the published single-robot results.'))
sec('4.5 Testing Procedure')
sub('4.5.1 Evaluation Method', O(485, 489))
sub('4.5.2 Validation Strategy', O(709, 713))
sub('4.5.3 Test Cases', O(715, 718))
sub('4.5.4 Testing of Live Training', O(776, 784))
sec('4.6 Summary', P('The system was implemented in Python and JavaScript around one simulation engine. It was checked in two ways: automated and interface tests show that the software behaves as specified, and paired evaluation episodes measure how well each controller drives. The results of the second are reported in Chapter 5.'))

# ---------- chapter 5 ----------
chapter(5, 'RESULTS AND DISCUSSION')
sec('5.1 Experimental Results', P('All figures and tables in this section come from simulation runs of the project code.'))
sub('5.1.1 Training', O(491, 497))
sub('5.1.2 Static Floors', O(499, 504))
sub('5.1.3 Moving Traffic', O(506, 511))
sub('5.1.4 Tight Battery: a Failure and its Fix', O(513, 524))
sub('5.1.5 Across Training Seeds', O(526, 530))
sub('5.1.6 Reward-Weight Ablation', O(532, 538))
sub('5.1.7 Dijkstra, the Third Classical Planner', O(540, 546))
sub('5.1.8 DQN, a Second Learning Algorithm', O(548, 555))
sub('5.1.9 Single-Robot PPO on the Live Floor', O(582, 586))
sub('5.1.10 Multi-Agent Results', O(603, 620))
sub('5.1.11 The Head-On Test', O(622, 625))
sub('5.1.12 The Model on the Live Floor', O(627, 628))
sub('5.1.13 A Real Live Training Run', O(763, 774))
sec('5.2 Performance Evaluation', P('The system is judged against the objectives of Section 1.4 by the evaluation metrics of Section 4.5.1 and by the questions summarised here.'), O(720, 722))
sec('5.3 Result Analysis and Discussion', O(731, 732))
sub('5.3.1 Threats to Validity', O(724, 729))
sub('5.3.2 Limits of the Live Training View', O(786, 790))
sec('5.4 Summary', P('A learned policy matched the optimal planner on static floors, traded some safety for speed in moving traffic, and needed a corrected reward before it could work with a tight battery. In the fleet, the trained team shared the floor, but a short written rule did as well at 5 robots. These are findings about the simulated warehouse and the seeds tested.'))

# ---------- chapter 6 ----------
chapter(6, 'CONCLUSION AND FUTURE SCOPE')
sec('6.1 Conclusion', O(793, 796))
sec('6.2 Limitations', BUL([
    'All work is in simulation. Robots move in discrete and synchronous steps on a grid, and nothing has been compared with a real warehouse or a real robot.',
    'Only three training seeds were used for each single-robot policy and five for each multi-agent arm.',
    'The reward weights were reasoned starting values and were not searched systematically.',
    'The obstacles never step onto the robot, so collision figures would change under harsher traffic.',
    'Task assignment and the decision to charge follow classical rules and are not learned.',
    'The live training view shows one run with one seed and works only on the machine that is training.']))
sec('6.3 Future Scope', O(798, 802))

# ---------- references and appendices ----------
add(title('REFERENCES', 1)[0])
for e in O(805, 824):
    t = txt(e)
    if t.startswith('[5]'):
        assert 'Scientific Reports, 2025,' in t
        settext(e, t.replace('Scientific Reports, 2025,', 'Scientific Reports, vol. 15, art. no. 7331, 2025,'))
    if t.startswith('[7]'):
        assert 'Discover Computing, Springer, 2026,' in t
        settext(e, t.replace('Discover Computing, Springer, 2026,', 'Discover Computing, vol. 29, art. no. 399, 2026,'))
    add([e])
app = O(826, 1594)
for i, e in enumerate(app):
    t = txt(e).strip()
    if re.fullmatch(r'APPENDIX [A-E]', t):
        TOC.append((1, f'{t}: {txt(app[i + 1]).strip()}', mark(e)))
    elif re.match(r'[A-E]\.\d ', t) and e.find(f'{W}pPr/{W}keepNext') is not None:
        TOC.append((2, t, mark(e)))
add(app)

# ---------- chapter / section cross references ----------
def rep(i, *pairs):
    j = next(k for k in (i, i - 1, i + 1, i - 2, i + 2) if pairs[0][0] in txt(B[k]))
    e = B[j]
    for a, b in pairs:
        hit = [t for t in e.iter(W + 't') if a in (t.text or '')]
        if hit:
            for t in hit: t.text = t.text.replace(a, b)
        else:
            assert a in txt(e), (j, a, txt(e)[:200])
            settext(e, txt(e).replace(a, b))
for i, pairs in [
    (294, [('Chapter 7', 'Chapter 5')]),
    (301, [('Chapter 5', 'Chapter 3')]), (302, [('Chapter 7', 'Chapter 3')]), (419, [('Section 5.5', 'Section 3.6.5')]),
    (435, [('Chapter 6', 'Chapter 5')]), (458, [('Chapter 6', 'Chapter 5')]), (459, [('Section 9.4', 'Section 5.3.1')]),
    (465, [('Chapter 10', 'Section 5.1.13')]), (469, [('Section 9.4', 'Section 5.3.1')]), (472, [('Section 6.9', 'Section 5.1.8')]),
    (475, [('Chapter 7', 'Chapter 5'), ('Chapter 10', 'Section 4.3.12')]),
    (477, [('Section 5.6', 'Section 3.6.6'), ('Section 6.5', 'Section 5.1.4')]),
    (486, [('Chapter 4', 'Chapter 3')]), (498, [('Section 6.5', 'Section 5.1.4')]), (674, [('Chapter 7', 'Chapter 5')]),
    (684, [('Chapter 6', 'Chapter 5')]), (698, [('Chapter 10', 'Section 4.3.12')]), (701, [('Section 6.5', 'Section 5.1.4')]),
    (711, [('Chapter 5', 'Chapter 3')]), (727, [('Chapter 5', 'Chapter 3')]), (775, [('Chapter 6', 'Chapter 5')]),
    (797, [('Chapter 10', 'Section 4.3.12')]), (829, [('Chapters 5', 'Chapters 3')]), (1531, [('Section 6.5', 'Section 5.1.4')]),
    (1583, [('Sections 6.8 and 6.9', 'Sections 5.1.7 and 5.1.8')])]:
    rep(i, *pairs)

# test count: 414 tests passed when re-run on 2026-12-14
for e in out:
    for p in ([e] if e.tag == W + 'p' else e.iter(W + 'p')):
        t = txt(p)
        if '391' in t:
            t2 = t.replace('The whole suite had 391 tests when Chapter 9 was written and has 414 now. All pass.', 'The whole suite has 414 tests, and all of them pass.')
            t2 = t2.replace('391 automated tests', '414 automated tests').replace('391 tests', '414 tests')
            if t2 != t: settext(p, t2)
            if '391' in t2: print('CHECK 391:', t2[:200])

# what PPO observes: never "only a 5x5 patch" - it also gets distances worked out
# from the floor plan, but never a route (corrected 2026-12-15)
OBS = [
    ('The learned policy receives only a 5 × 5 patch around itself and a few scalars.',
     'The learned policy is never given a route. It receives a 5 × 5 patch around itself and a few '
     'scalars about its target, battery and nearest charger, including the shortest-path distance to the '
     'target, which is worked out from the floor plan.'),
    ('This is deliberate: it is the assumption under which a real robot with local sensing would work, '
     'and it is what makes the comparison against a full-information planner meaningful.',
     'Two of those numbers, the shortest-path distances to the target and to the nearest charger, are worked '
     'out from the floor plan, so the agent knows how far it has to go but is never given a route, and moving '
     'obstacles are not part of that distance. This is deliberate: it is close to a real robot that has a '
     'floor plan and local sensing, and it keeps the comparison against a full-information planner meaningful.'),
    ('a policy that sees only a 5 × 5 patch and a few scalars reproduces',
     'a policy that is never given a route, and sees a 5 × 5 patch and a few scalars, reproduces'),
    ('can match an optimal planner from a local view alone,',
     'can match an optimal planner without being given a route, from a local view and a distance hint,'),
]
obs_done = []
for e in out:
    for p in ([e] if e.tag == W + 'p' else e.iter(W + 'p')):
        t = txt(p)
        t2 = t
        for a, b in OBS:
            if a in t2:
                t2 = t2.replace(a, b); obs_done.append(a)
        if t2 != t: settext(p, t2)
assert sorted(obs_done) == sorted(a for a, _ in OBS), obs_done

for e in out:
    for t in e.iter(W + 't'):
        if t.text:
            t.text = t.text.replace('Chapters 3, 8 and 10', 'Chapters 3, 4 and 5').replace('feature of Chapter 10', 'feature of Section 4.3.12')
done = set()
for e in out:
    for t in e.iter(W + 't'):
        for a, b in (('jams that Chapter 5', 'jams that Section 4.3.6'), ('Chapter 5 describes the design used here', 'Section 3.5.5 describes the design used here')):
            if t.text and a in t.text: t.text = t.text.replace(a, b); done.add(a)
    for a, b in (('jams that Chapter 5', 'jams that Section 4.3.6'), ('Chapter 5 describes the design used here', 'Section 3.5.5 describes the design used here')):
        if a in txt(e): settext(e, txt(e).replace(a, b)); done.add(a)
assert len(done) == 2, done
assert not any(re.search(r'Chapters? (7|8|9|10)\b|3, 8 and 10', txt(e)) for e in out), [txt(e)[:150] for e in out if re.search(r'Chapters? (7|8|9|10)\b|3, 8 and 10', txt(e))]

# ---------- renumber figures and tables chapter-wise ----------
cur = '0'; cnt = {}; fmap = {}; tmap = {}; caps = []
for e in out:
    t = txt(e).strip()
    m = re.match(r'CHAPTER (\d)\b', t)
    if m: cur = m.group(1)
    m = re.fullmatch(r'APPENDIX ([A-E])', t)
    if m: cur = m.group(1)
    m = re.match(r'(Fig|Table) ([0-9A-E]+\.\d+)(?=\s)', t)
    if m and e.tag == W + 'p' and e.find('.//' + W + 'bookmarkStart') is not None:
        k = m.group(1)
        cnt[(k, cur)] = cnt.get((k, cur), 0) + 1
        new = f'{cur}.{cnt[(k, cur)]}'
        (fmap if k == 'Fig' else tmap)[m.group(2)] = new
        caps.append((k, new, t[m.end():].strip(), e.find('.//' + W + 'bookmarkStart').get(W + 'name'), e))

def remap(s):
    s = re.sub(r'\b(?:Fig\.?|Figure) (\d+\.\d+)', lambda m: 'Fig. ' + fmap.get(m.group(1), '??' + m.group(1)), s)
    return re.sub(r'\bTable ([0-9A-E]+\.\d+)', lambda m: 'Table ' + tmap.get(m.group(1), '??' + m.group(1)), s)
original = {id(e) for e in B}
for e in out:
    if id(e) not in original:
        continue
    for p in ([e] if e.tag == W + 'p' else e.iter(W + 'p')):
        full = txt(p)
        new = remap(full)
        if new != full:
            parts = [t.text or '' for t in p.iter(W + 't')]
            if ''.join(remap(x) for x in parts) == new:
                for t in p.iter(W + 't'): t.text = remap(t.text or '')
            else:
                settext(p, new)
# the one new paragraph that cites a table already uses the new number (Table 3.2)
assert not any('??' in txt(e) for e in out), [txt(e)[:100] for e in out if '??' in txt(e)]

# every figure and table must be mentioned in the text
added = 0
for k, no, cap, bm, capel in caps:
    ref = ('Fig. ' if k == 'Fig' else 'Table ') + no
    if not any(re.search(re.escape(ref) + r'(?!\d)', txt(e)) for e in out if e is not capel):
        i = out.index(capel)
        if k == 'Fig': i -= 1  # keep the picture with its caption
        out[i:i] = list(P(f'{ref} presents this item: {cap}.' if False else f'The details are given in {ref}.' if k == 'Table' else f'This is illustrated in {ref}.'))
        added += 1
print('added references', added)

# ---------- front matter ----------
front = []
def f(*p):
    for x in p: front.extend(list(x))
logo = copy.deepcopy(B[15] if B[15].find('.//{*}blip') is not None else B[3])
# order as in the department's template (ECE_Final_Year_Project_Report_Template_BEC_Final.docx):
# logo, college, department, affiliation; an outer cover and an inner title page before the certificate
LOGO_ID = [900]
def logo_copy():
    p = copy.deepcopy(logo)
    for d in p.iter('{*}docPr'):
        LOGO_ID[0] += 1; d.set('id', str(LOGO_ID[0]))
    return [p]
def college():
    return [logo_copy(), C('BASAVESHWAR ENGINEERING COLLEGE, BAGALKOTE', b=True, sz=26, before=120, after=60),
            C(f'DEPARTMENT OF {DEPT.upper()}', b=True, after=60)]
def cover(gap):
    return [*college(), C('Affiliated to VTU, Belagavi, Approved by AICTE, New Delhi', sz=20, after=gap),
            C('A PROJECT REPORT ON', b=True, sz=28, after=160), C(TITLE.upper(), b=True, sz=32, after=gap // 2),
            C('Submitted in partial fulfillment of the requirements for the award of the degree of', sz=22, after=120),
            C('BACHELOR OF ENGINEERING', b=True, sz=28, after=40), C('in', sz=22, after=40), C(DEPT.upper(), b=True, sz=28, after=gap // 2),
            C('Submitted by', b=True, after=80), *[C(f'{n.upper()} – {u}', after=40) for n, u in STU],
            C('Under the guidance of', b=True, before=160, after=80), C(GUIDE.upper(), b=True, after=40),
            C(GUIDE_DESIG.upper(), b=True, sz=20, after=gap * 2), C('2026–2027', b=True, after=0)]
f(*cover(1000), PB(), *cover(850))
names = ', '.join(f'{n} ({u})' for n, u in STU[:-1]) + f' and {STU[-1][0]} ({STU[-1][1]})'
f(PB(), *college(), C('CERTIFICATE', b=True, sz=32, before=360, after=240),
  PM([(f'This is to certify that the project work carried out by the following students: {names} entitled ', False), (f'“{TITLE}”', True), (f' is in partial fulfillment of the requirements for the award of the degree of Bachelor of Engineering in {DEPT} of Visvesvaraya Technological University, Belagavi, during the academic year 2026–2027. It is certified that the project work has been carried out under our supervision and that the corrections/suggestions indicated during the evaluation have been incorporated in the report.', False)]),
  C('', after=480))
sig = copy.deepcopy(B[28])
for c, (role, name) in zip(sig.findall(f'{W}tr/{W}tc'), [('Project Guide', GUIDE), ('Project Coordinator', 'Dr. Govindraj Chittapur'), ('Head of the Department', 'Dr. V. B. Pagi'), ('Principal', 'Dr. B. R. Hiremath')]):
    for p in c.findall(W + 'p'): c.remove(p)
    for x in (C(role, sz=20, after=40), C(name, sz=20, after=0)): c.append(x[0])
decl, _ = title('DECLARATION')
def decl_table():
    nb = ''.join(f'<w:{x} w:val="none" w:sz="0" w:space="0" w:color="auto"/>' for x in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'))
    def c(t, w, b=False): return f'<w:tc><w:tcPr><w:tcW w:w="{w}" w:type="dxa"/><w:vAlign w:val="bottom"/></w:tcPr><w:p><w:pPr><w:spacing w:after="0"/></w:pPr>{run(t, b)}</w:p></w:tc>'
    ws = (3402, 2093, 2699)
    rows = '<w:tr>' + ''.join(c(t, w, True) for t, w in zip(('Name', 'USN', 'Signature'), ws)) + '</w:tr>'
    rows += ''.join('<w:tr><w:trPr><w:trHeight w:val="573"/></w:trPr>' + c(n, ws[0]) + c(u, ws[1]) + c('_______________', ws[2]) + '</w:tr>' for n, u in STU)
    return X(f'<w:tbl><w:tblPr><w:tblW w:w="0" w:type="auto"/><w:tblBorders>{nb}</w:tblBorders></w:tblPr><w:tblGrid>' + ''.join(f'<w:gridCol w:w="{w}"/>' for w in ws) + f'</w:tblGrid>{rows}</w:tbl>')
f([sig], C('External Viva-Voce Examination', jc='left', before=360, after=200),
  para('Name of Examiner                                                        Signature with Date', jc='left'),
  *[para(f'{n}. ______________________________          ______________________', jc='left', after=240) for n in (1, 2, 3)])
f(decl,
  PM([('We hereby declare that the project work entitled “', False), (TITLE, True), (f'” is the original work carried out by us under the guidance of {GUIDE}, {GUIDE_DESIG}, Department of {DEPT}, Basaveshwar Engineering College, Bagalkote.', False)]),
  P('We further declare that this work has not been submitted, either in whole or in part, to any other university or institution for the award of any degree or diploma. All sources of information and material used in this report have been duly acknowledged and cited.'),
  C('', after=360), decl_table(),
  para('Place: Bagalkote', jc='left', before=240, after=60), para('Date:', jc='left'))
f(title('ACKNOWLEDGEMENT')[0],
  P(f'We thank our project guide, {GUIDE}, {GUIDE_DESIG}, Department of {DEPT}, for reviewing our work and for the suggestions that kept the project focused and its claims measured. We thank our project coordinator, Dr. Govindraj Chittapur, for organising the project reviews and giving timely feedback.'),
  P(f'We are grateful to Dr. V. B. Pagi, Head of the Department of {DEPT}, and to Dr. B. R. Hiremath, Principal, for their support and for the facilities that made this work possible. We thank the faculty members and technical staff of the department for their cooperation.'),
  P('Each of us also thanks the other members of the team for sharing the work, and our parents and families for their patience and encouragement.'),
  *[para(f'{n} ({u})', jc='right', after=40) for n, u in STU])
abstract = [
    'Warehouse operators must choose a floor layout, a fleet size and a battery capacity before buying mobile robots, and mistakes appear only in operation. This project builds a simulation to test such choices and to study whether reinforcement learning can drive warehouse robots as well as classical route planning.',
    'A grid warehouse with a Gymnasium interface, a 37-number local observation, five actions and a potential-shaped reward was implemented. Proximal Policy Optimization (PPO) and Deep Q-Network (DQN) policies were compared with A*, breadth-first search and Dijkstra planners on paired episodes, and a shared fleet policy was trained with Independent Proximal Policy Optimization (IPPO) and Multi-Agent Proximal Policy Optimization (MAPPO). A FastAPI backend and a React website present the system.',
    'On static floors PPO matched A* in all 30 episodes. With moving traffic it was 1.6 steps faster but caused 0.47 collisions per episode against none for A*. Under a tight battery it failed until a flaw in the reward was corrected, after which it delivered in 27 of 30 episodes. The trained team shared the floor, but a short written rule matched it at 5 robots. All results are from simulation.']
print('abstract words', len(' '.join(abstract).split()))
ab, abm = title('ABSTRACT')
f(ab, *[P(t) for t in abstract], para('Keywords: Warehouse Automation, Reinforcement Learning, Proximal Policy Optimization, Multi-Agent Systems, Path Planning', jc='left'))
cut = len(front)

BD = ''.join(f'<w:{x} w:val="single" w:sz="4" w:space="0" w:color="000000"/>' for x in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'))
def tc(w, inner, jc='left', head=False, ind=0):
    fill = '<w:shd w:val="clear" w:color="auto" w:fill="D9D9D9"/>' if head else ''
    return f'<w:tc><w:tcPr><w:tcW w:w="{w}" w:type="dxa"/>{fill}<w:vAlign w:val="center"/></w:tcPr><w:p><w:pPr><w:spacing w:before="30" w:after="30"/><w:ind w:left="{ind}"/><w:jc w:val="{jc}"/></w:pPr>{inner}</w:p></w:tc>'
def pref(bm):
    return f'<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText xml:space="preserve"> PAGEREF {bm} \\h </w:instrText></w:r><w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:t>1</w:t></w:r><w:r><w:fldChar w:fldCharType="end"/></w:r>'
def table(widths, header, rows):
    g = ''.join(f'<w:gridCol w:w="{w}"/>' for w in widths)
    h = '<w:tr><w:trPr><w:tblHeader/></w:trPr>' + ''.join(tc(w, run(t, True), 'center', True) for w, t in zip(widths, header)) + '</w:tr>'
    body_ = ''.join('<w:tr><w:trPr><w:cantSplit/></w:trPr>' + ''.join(tc(w, c[0], c[1], False, c[2]) for w, c in zip(widths, r)) + '</w:tr>' for r in rows)
    return X(f'<w:tbl><w:tblPr><w:tblW w:w="8640" w:type="dxa"/><w:tblBorders>{BD}</w:tblBorders><w:tblLayout w:type="fixed"/></w:tblPr><w:tblGrid>{g}</w:tblGrid>{h}{body_}</w:tbl>')
toc_t, _ = title('TABLE OF CONTENTS')
lof_t, lofb = title('LIST OF FIGURES')
lot_t, lotb = title('LIST OF TABLES')
ac_t, acb = title('LIST OF ACRONYMS')
items = [(1, 'List of Figures', lofb), (1, 'List of Tables', lotb), (1, 'List of Acronyms', acb)] + TOC
f(toc_t, table([7340, 1300], ['CONTENTS', 'PAGE NO.'], [[(run(t, l == 1), 'left', {1: 0, 2: 300, 3: 640}[l]), (pref(bm), 'center', 0)] for l, t, bm in items]))
for heading, kind, label in ((lof_t, 'Fig', 'Figure No.'), (lot_t, 'Table', 'Table No.')):
    pre = 'Fig. ' if kind == 'Fig' else 'Table '
    f(heading, table([1700, 5640, 1300], [label, 'Title / Caption', 'Page No.'], [[(run(pre + no), 'center', 0), (run(cap), 'left', 0), (pref(bm), 'center', 0)] for k, no, cap, bm, _ in caps if k == kind]))
for k, no, cap, bm, capel in caps:
    if k == 'Fig':
        settext(capel, f'Fig. {no} {cap}')

acr = [('A*', 'A-Star Search Algorithm'), ('AI', 'Artificial Intelligence'), ('API', 'Application Programming Interface'), ('BFS', 'Breadth-First Search'), ('CI', 'Confidence Interval'), ('CPU', 'Central Processing Unit'), ('DQN', 'Deep Q-Network'), ('HTTP', 'Hypertext Transfer Protocol'), ('IPPO', 'Independent Proximal Policy Optimization'), ('JSON', 'JavaScript Object Notation'), ('MAPPO', 'Multi-Agent Proximal Policy Optimization'), ('MARL', 'Multi-Agent Reinforcement Learning'), ('MDP', 'Markov Decision Process'), ('PPO', 'Proximal Policy Optimization'), ('RL', 'Reinforcement Learning'), ('UI', 'User Interface'), ('VTU', 'Visvesvaraya Technological University')]
def cell(t, w, h):
    fill = '<w:shd w:val="clear" w:color="auto" w:fill="D9D9D9"/>' if h else ''
    return f'<w:tc><w:tcPr><w:tcW w:w="{w}" w:type="dxa"/>{fill}</w:tcPr><w:p><w:pPr><w:spacing w:before="40" w:after="40"/><w:jc w:val="center"/></w:pPr>{run(t, h)}</w:p></w:tc>'
bd = ''.join(f'<w:{s} w:val="single" w:sz="4" w:space="0" w:color="000000"/>' for s in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'))
rows = ''.join('<w:tr>' + cell(a, 2400, k == 0) + cell(b, 6240, k == 0) + '</w:tr>' for k, (a, b) in enumerate([('Abbreviation / Symbol', 'Description')] + acr))
f(ac_t, X(f'<w:tbl><w:tblPr><w:tblW w:w="8640" w:type="dxa"/><w:tblBorders>{bd}</w:tblBorders></w:tblPr><w:tblGrid><w:gridCol w:w="2400"/><w:gridCol w:w="6240"/></w:tblGrid>{rows}</w:tbl>'))

# ---------- page setup: left 1.25in, right 1in, top and bottom 0.75in ----------
sects = [B[32].find(f'{W}pPr/{W}sectPr'), B[244].find(f'{W}pPr/{W}sectPr'), B[1595]]
for s in sects:
    for x in s.findall(W + 'pgBorders'): s.remove(x)
    m = s.find(W + 'pgMar')
    for k, v in (('left', 1800), ('right', 1440), ('top', 1080), ('bottom', 1080)):
        m.set(W + k, str(v))
def brk(s):
    p = X('<w:p><w:pPr/></w:p>')[0]
    p.find(W + 'pPr').append(copy.deepcopy(s))
    return p
def nobreak(p):
    x = p.find(f'{W}pPr/{W}pageBreakBefore')
    p.find(W + 'pPr').remove(x)
nobreak(toc_t[0]); nobreak(out[0])
# section 2 (contents and lists): same header and footer as the body, numbered i, ii, ... as in the sample
for ref in sects[2].findall(W + 'headerReference') + sects[2].findall(W + 'footerReference'):
    if ref.get(W + 'type') == 'default':
        sects[1].insert(0, copy.deepcopy(ref))
for x in sects[1].findall(W + 'pgNumType'): sects[1].remove(x)
sects[1].find(W + 'cols').addprevious(X('<w:pgNumType w:fmt="lowerRoman" w:start="1"/>')[0])
for x in sects[1].findall(W + 'titlePg'): sects[1].remove(x)

new = front[:cut] + [brk(sects[0])] + front[cut:] + [brk(sects[1])] + out + [sects[2]]
for c in list(body): body.remove(c)
for e in new: body.append(e)

# fit tables and pictures into the narrower text width
MAXW = 8640
for t in body.iter(W + 'tbl'):
    cols = t.findall(f'{W}tblGrid/{W}gridCol')
    tot = sum(int(c.get(W + 'w')) for c in cols)
    if tot > MAXW:
        r = MAXW / tot
        for el in list(cols) + list(t.iter(W + 'tcW')) + [t.find(f'{W}tblPr/{W}tblW')]:
            if el is not None and el.get(W + 'type', 'dxa') == 'dxa':
                el.set(W + 'w', str(int(int(el.get(W + 'w')) * r)))
for d in body.iter('{*}inline'):
    cx = int(d.find('{*}extent').get('cx'))
    if cx > MAXW * 635:
        r = MAXW * 635 / cx
        for el in [d.find('{*}extent')] + list(d.iter('{http://schemas.openxmlformats.org/drawingml/2006/main}ext')):
            if el.get('cx'):
                el.set('cx', str(int(int(el.get('cx')) * r)))
                el.set('cy', str(int(int(el.get('cy')) * r)))
BW = 'L:/Major_Project/Project_Report/ECE_format/figures_bw/fig_bw/'
# names are the media files of the SOURCE docx (MP_Report_Warehouse_RL.docx); matched by picture correlation on 2026-12-18
SWAP = {'image5.png': 'fig_architecture.png', 'image6.png': 'fig_dataflow.png', 'image7.png': 'fig_usecase.png', 'image8.png': 'fig_sequence.png',
        'image9.png': 'fig_floors.png', 'image10.png': 'fig_mdp.png', 'image11.png': 'fig_training_ppo.png', 'image12.png': 'fig_static.png',
        'image13.png': 'fig_dynamic.png', 'image14.png': 'fig_battery.png', 'image15.png': 'fig_ablation.png', 'image16.png': 'fig_nodes.png',
        'image17.png': 'fig_dqn_ppo.png', 'image18.png': 'fig_fleet_floors.png', 'image19.png': 'fig_priority.png', 'image20.png': 'fig_marl.png',
        'image21.png': 'fig_marl_training.png', 'image22.png': 'fig_marl_finished.png', 'image23.png': 'fig_marl_steps.png', 'image24.png': 'fig_headon.png'}
GREY = {'image35.png'}  # the live training curve: drawn elsewhere, printed as greyscale
from PIL import Image
import io
rels = dict(re.findall(r'Id="(rId\d+)"[^>]*Target="media/([^"]+)"', zin.read('word/_rels/document.xml.rels').decode()))
rels.update({b: a for a, b in re.findall(r'Target="media/([^"]+)"[^>]*Id="(rId\d+)"', zin.read('word/_rels/document.xml.rels').decode())})
swapped = 0
for d in body.iter('{*}inline'):
    blip = d.find('.//{*}blip')
    media = rels.get(blip.get('{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed')) if blip is not None else None
    if media in SWAP:
        im = Image.open(BW + SWAP[media]); asp = im.width / im.height
        for el in [d.find('{*}extent')] + list(d.iter('{http://schemas.openxmlformats.org/drawingml/2006/main}ext')):
            if el.get('cx'): el.set('cy', str(int(int(el.get('cx')) / asp)))
        swapped += 1
print('pictures swapped to black and white', swapped)
for b in list(body.iter(W + 'lastRenderedPageBreak')):
    b.getparent().remove(b)

zout = zipfile.ZipFile(OUT, 'w', zipfile.ZIP_DEFLATED)
for n in zin.namelist():
    data = zin.read(n)
    if n == 'word/document.xml':
        data = etree.tostring(root, xml_declaration=True, encoding='UTF-8', standalone=True)
    if n == 'word/numbering.xml':
        s = data.decode('utf-8')
        absid = re.search(rf'<w:num w:numId="{numbered}"[^>]*>\s*<w:abstractNumId w:val="(\d+)"/>', s).group(1)
        assert f'w:numId="{OBJ_NUM}"' not in s
        new = (f'<w:num w:numId="{OBJ_NUM}"><w:abstractNumId w:val="{absid}"/>'
               f'<w:lvlOverride w:ilvl="0"><w:startOverride w:val="1"/></w:lvlOverride></w:num>')
        last = s.rindex('</w:num>') + len('</w:num>')
        data = (s[:last] + new + s[last:]).encode('utf-8')
    if n == 'word/document.xml':
        data = data.replace(b'D9E2F3', b'D9D9D9')  # grey, not blue, table headings for black-and-white printing
    if n == 'word/styles.xml':
        data = re.sub(rb'<w:color w:val="(2E74B5|1F4D78|44546A|0563C1)"', b'<w:color w:val="000000"', data)
    if n in ('word/header4.xml', 'word/footer4.xml'):
        # as in the sample report (the user chose this on 2026-12-18): project title at the top over a double rule;
        # double rule, department and page number at the bottom. Black, for black-and-white printing.
        if 'header' in n:
            p = ('<w:p><w:pPr><w:pBdr><w:bottom w:val="thickThinSmallGap" w:sz="18" w:space="1" w:color="000000"/></w:pBdr></w:pPr>'
                 f'<w:r><w:rPr><w:sz w:val="18"/><w:szCs w:val="18"/></w:rPr><w:t>{escape(TITLE)}</w:t></w:r></w:p>')
        else:
            rp = '<w:rPr><w:rFonts w:ascii="Cambria" w:hAnsi="Cambria"/><w:sz w:val="22"/><w:szCs w:val="22"/></w:rPr>'
            p = ('<w:p><w:pPr><w:pBdr><w:top w:val="thinThickSmallGap" w:sz="18" w:space="1" w:color="000000"/></w:pBdr></w:pPr>'
                 f'<w:r>{rp}<w:t>Department of {DEPT}</w:t></w:r><w:r>{rp}<w:ptab w:relativeTo="margin" w:alignment="right" w:leader="none"/></w:r>'
                 f'<w:r>{rp}<w:t xml:space="preserve">Page </w:t></w:r><w:r>{rp}<w:fldChar w:fldCharType="begin"/></w:r>'
                 f'<w:r>{rp}<w:instrText xml:space="preserve"> PAGE </w:instrText></w:r><w:r>{rp}<w:fldChar w:fldCharType="separate"/></w:r>'
                 f'<w:r>{rp}<w:t>1</w:t></w:r><w:r>{rp}<w:fldChar w:fldCharType="end"/></w:r></w:p>')
        d0 = data.decode('utf-8')
        a = d0.index('<w:p '); b = d0.rindex('</w:p>') + len('</w:p>')
        data = (d0[:a] + p + d0[b:]).encode('utf-8')
    if n.startswith('word/media/') and n.split('/')[-1] in SWAP:
        data = open(BW + SWAP[n.split('/')[-1]], 'rb').read()
    if n.startswith('word/media/') and n.split('/')[-1] in GREY:
        buf = io.BytesIO(); Image.open(io.BytesIO(data)).convert('L').save(buf, 'PNG'); data = buf.getvalue()
    zout.writestr(n, data)
zout.close()
print('figs', sum(c[0] == 'Fig' for c in caps), 'tables', sum(c[0] == 'Table' for c in caps))

import csv, re, zipfile, ast
src=open('fill.py',encoding='utf-8').read()
T=ast.literal_eval(src[src.index('T={')+2:src.index('stages=[')].strip())
X={}
X['Goutam']="""states, actions, rewards and returns|how an agent's decision is modelled step by step|the clipped update and why it keeps training stable|A*, BFS and Dijkstra on grid maps|where robots and learning are used in warehouses
shelf blocks, aisles, packing and charging cells|what happens when a move hits a wall, shelf or obstacle|energy per move, charging, pickup and drop-off|the local view the robot gets and its five actions|rewards for progress and delivery, penalties for collisions and delay
the grid, robot state and one step of simulated time|seeded pickup and drop-off points a minimum distance apart|random-walk traffic that never steps onto the robot|low and critical levels and charging stations|reset, step and episode ending|the 37 values: positions, target, battery and nearby cells|distance-based progress without rewarding loitering|Manhattan heuristic and replanning around obstacles|the uninformed search used for comparison|hyperparameters, parallel environments and model saving|learning curves and success on fixed layouts|collisions and detours around moving traffic|success rate, steps, collisions and energy|the same seeds for every controller so results are paired
many robots sharing one floor and blocking rules|assigning each waiting order to the closest free robot|reserve charge and free access to chargers|which results hold across training seeds|detecting robots that block each other and freeing them
observations and actions for each robot in a team|a shared policy, with and without a central critic|shortest paths and cells searched compared with A*|a value-based learner against PPO on the default floor
showing real training as it happens, with nothing recorded beforehand|a background PPO run and its API routes|the current path in bold and earlier ones fading|tiny real runs checking paths, stopping and failures|the environment, reward and algorithm sections|checking tables and figures against the result files"""
X['Prerana']="""how orders, stock and robots are tracked|routes, methods, status codes and JSON|request models, routing and the test server|what a run must save so it can be replayed|how software and robots are used in warehouses
which actions the website needs from the server|field names, types and error replies|file naming by scenario, controller and seed|separating routes from service logic|which problems return 400, 404 or 422
app creation, routers and local running|reporting status and the available scenarios|choosing scenario, controller and seed for a run|keeping simulation logic out of the routes|making the trained PPO policies available to requests|rejecting unknown names, bad seeds and oversized grids|replies a user can understand|frames of robot, task and obstacle positions|summaries and per-episode metrics|serving measured results to the website|supplying recorded episodes to the dashboard|checking a user's grid before simulating it|allowing the website's origin to call the API|requests, replies and failure cases
start, add order and advance calls|keeping one running warehouse between requests|normal and urgent orders|sending the floor state as it changes|queueing, delivery and invalid coordinates
end-to-end requests with expected and actual results|wrong input and the status code returned|running the API on a host and connecting the website|comparing replies with the saved result files
normal use and error handling|start, stop, conflicts and local-only access|the API and implementation sections|listing each endpoint and its inputs|IDs, expected results and pass status|running the backend and website together"""
X['Srushti']="""how warehouse activity is shown on screen|components, state and effects|drawing grids and moving objects|choosing charts and tables for results|how warehouse systems present information to users
the arrangement of map, controls and metrics|the layers from simulator to website|what a user can do in the system|the order of calls during a live run|how a scenario becomes results and replays
project structure and build tool|navigation, panels and consistent styling|cells for shelves, stations, robot and obstacles|play, pause, step and speed|reading the saved JSON files|steps, collisions, battery and status|PPO against the classical planners|switching between warehouse scenarios|painting shelves and stations on a grid|messages when a drawn floor is not usable|sending the floor to the backend and replaying it|plain explanations of the project|controls and display on different screen sizes|setup steps and usage
placing orders and watching robots|showing many robots and their targets|waiting and delivered orders|readability on a projector|the demo steps and project status
clearer navigation and a new look|saying what the system is for in plain words|findings presented with the measured numbers|layout and text on each page
writing and formatting the chapters|capturing clear screens of the system|abstract, method and results|keeping diagrams consistent with the system|spelling, numbering and references|display of robots, trails and the reward chart"""
done={}
for name,(skills,per) in T.items():
    info={}
    for topics,line in zip(per,X[name].split('\n')):
        a,b=topics.split('|'),line.split('|'); assert len(a)==len(b),(name,topics)
        info.update(zip(a,b))
    rows=list(csv.reader(open(f'Diary_{name}.csv',encoding='utf-8-sig')))
    pats=[(r'^Read introductory material on (.+)\.$','The focus was on {d}. This gave the background needed before starting our own design.','Next step is to note what applies to our project.'),
          (r'^Made notes on (.+)\.$','The notes cover {d}.','Organised these points so they can be used in design and in the report.'),
          (r'^Discussed (.+) with the team.*$','The discussion covered {d}.','Linked the idea to our simulated warehouse.'),
          (r'^Studied and planned (.+)\.$','The plan covers {d}.','Listed the steps to carry out before working on it.'),
          (r'^Worked on (.+)\.$','The work dealt with {d}.','Kept it consistent with the rest of the project.'),
          (r'^Checked and refined (.+)\.$','The check looked at {d}.','Tidied the parts that were unclear.')]
    for r in rows[1:]:
        for p,s,l in pats:
            m=re.match(p,r[3])
            if m and m.group(1) in info:
                d=info[m.group(1)]
                r[3]+=' '+s.format(d=d); r[6]+=f' It gave a clearer picture of {d}. '+l; break
        assert len(r[3])<=2000 and len(r[6])<=2000
    done[name]=rows
    csv.writer(open(f'Diary_{name}.csv','w',newline='',encoding='utf-8-sig')).writerows(rows)
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill
for name,rows in done.items():
    wb=Workbook(); ws=wb.active; ws.title=name
    for r in rows: ws.append(r)
    for c,w in zip('ABCDEFGH',[12,6,10,70,16,24,70,26]): ws.column_dimensions[c].width=w
    for row in ws.iter_rows():
        for c in row: c.alignment=Alignment(wrap_text=True,vertical='top')
    for c in ws[1]: c.font=Font(bold=True); c.fill=PatternFill('solid',fgColor='D9E2F3')
    ws.freeze_panes='B2'; wb.save(f'Diary_{name}.xlsx')
    print(name,sum(len(r[3])>90 for r in rows[1:]),len(rows)-1)
with zipfile.ZipFile('VTU_Diaries.zip','w') as z:
    for n in done: z.write(f'Diary_{n}.xlsx')

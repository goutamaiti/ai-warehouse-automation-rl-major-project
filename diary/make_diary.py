import csv, datetime as dt
H=['Date','Day','Hours worked','Work Summary','Reference Links','Skills Used','Learnings / Outcomes','Blockers / Risks']
def e(s,k,l,b=''): return (s,k,l,b)
G={
'09-04':e('Set up the project repository and integrated the simulation and PPO, backend and frontend modules.','Python, Git, Reinforcement Learning','The three modules now work together from one repository.'),
'10-17':e('Built the multi-robot fleet engine with a shared order queue and nearest-robot dispatch, added battery handling and a realistic floor with one-way aisles, and fixed battery-aware PPO.','Python, Reinforcement Learning, Simulation','Learned to freeze single-robot behaviour in tests before extending it to a fleet.','A false deadlock and robots blocking the chargers had to be fixed.'),
'10-29':e('Ran the three-seed study, fixed defects found by fuzz testing and fixed two failures on the live floor.','Python, Testing, Reinforcement Learning','Learned which results hold across training seeds and which do not.','Five defects were found in the bug sweep.'),
'10-30':e('Fixed three fleet deadlocks found in a 120-run stress test, added order priorities and recorded the reward ablation study.','Python, Testing, Reinforcement Learning','Learned how removing each reward term changes behaviour.','Deadlocks on the live floor.'),
'12-02':e('Designed and built the live training view: training service, API and a page showing robots with fading path trails. Fixed review findings.','Python, FastAPI, React, Reinforcement Learning','Training can now be watched while it happens.','The first snapshot version was replaced with a real-time view.'),
}
P={'09-04':e('Submitted the Backend and Data module for integration into the project repository.','Python, FastAPI, Git','Backend module added to the shared repository.')}
S={'09-04':e('Submitted the Frontend and Documentation module for integration into the project repository.','React, JavaScript, Git','Frontend module added to the shared repository.')}
GB=[('Warehouse grid simulator: layout, movement, collisions, battery, tasks','Python, Simulation'),('Gymnasium environment: 37-value observation and reward function','Python, Reinforcement Learning'),('PPO training and evaluation on the single-robot floors','Reinforcement Learning, Stable-Baselines3'),('A* and BFS baselines for comparison','Python, Algorithms'),('Multi-agent training (IPPO / MAPPO) and testing','Reinforcement Learning'),('Dijkstra and DQN comparison runs','Python, Reinforcement Learning')]
PB=[('FastAPI application and routes for scenarios, runs and results','Python, FastAPI'),('Simulation service connecting the API to the simulator and policies','Python'),('Input validation and error messages for the API','Python, FastAPI'),('Recording episodes and storing results as JSON','Python, JSON'),('Live floor (fleet) API and session handling','Python, FastAPI'),('Backend tests and API test cases','Testing')]
SB=[('Dashboard setup and episode replay on a canvas','React, JavaScript'),('Warehouse editor for drawing a floor and testing it','React, JavaScript'),('Result comparison charts and the research page','React, CSS'),('Live floor page with the order queue table','React'),('Map colours and dark mode','CSS'),('README, experiment notes, demo script and project status documents','Documentation')]
hol={dt.date(2026,8,15),dt.date(2026,10,2)}
for name,known,bank in [('Goutam',G,GB),('Prerana',P,PB),('Srushti',S,SB)]:
    with open(f'Diary_{name}.csv','w',newline='',encoding='utf-8-sig') as f:
        w=csv.writer(f); w.writerow(H); d=dt.date(2026,8,1); n=0
        while d<=dt.date(2026,12,3):
            if d.weekday()!=6 and d not in hol:
                k=known.get(d.strftime('%m-%d'))
                w.writerow([d.isoformat(),d.strftime('%a'),'']+([k[0],'',k[1],k[2],k[3]] if k else ['']*5)); n+=1
            d+=dt.timedelta(1)
    with open(f'Task_list_{name}.csv','w',newline='',encoding='utf-8-sig') as f:
        w=csv.writer(f); w.writerow(['Task in this module','Skills','Dates you worked on it']); w.writerows([[a,b,''] for a,b in bank])
    print(name,n,len(known))

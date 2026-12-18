import csv, datetime as dt
D=dt.date
periods=[(D(2026,8,1),D(2026,8,16)),(D(2026,8,17),D(2026,8,31)),(D(2026,9,1),D(2026,10,16)),(D(2026,10,17),D(2026,10,31)),(D(2026,11,1),D(2026,11,15)),(D(2026,11,16),D(2026,12,3))]
T={
'Goutam':("Python, Reinforcement Learning",[
"reinforcement learning basics|Markov decision processes|the PPO algorithm|path planning methods for warehouse robots|related work on warehouse automation",
"the warehouse grid layout|robot movement and collision rules|the battery and task model|the observation and action space|the reward function",
"the grid simulator|task generation|moving obstacles|the battery and charging logic|the Gymnasium environment|the observation vector|reward shaping|the A* baseline|the BFS baseline|the PPO training script|PPO training on the static floors|PPO training with moving obstacles|the evaluation metrics|the comparison of PPO with the planners",
"the multi-robot fleet engine|order dispatch to the nearest robot|fleet battery management|the multi-seed study|deadlock handling on the live floor",
"the multi-agent environment|IPPO and MAPPO training|the Dijkstra baseline|the DQN comparison",
"the live training design|the live training service|path trails of the training robots|testing of live training|the simulation chapters of the report|review of the results"]),
'Prerana':("Python, FastAPI",[
"warehouse management systems|REST API concepts|the FastAPI framework|data formats for simulation results|related work on warehouse automation",
"the list of API endpoints|request and response formats|the result storage structure|the backend folder structure|error handling rules",
"the FastAPI application setup|the health and scenario routes|the simulation run route|the simulation service|loading of trained models|input validation|error messages|episode recording|storing results as JSON|the results route|the replay data route|handling of drawn layouts|cross-origin settings|backend unit tests",
"the fleet API routes|fleet session handling|the order queue and priorities|streaming of the live floor|backend tests for the fleet",
"API test cases|validation test cases|hosting setup for the backend|checking results served by the API",
"testing of the backend|the live training API tests|the backend sections of the report|API documentation|the test case tables|final checks of the system"]),
'Srushti':("React, JavaScript, Documentation",[
"warehouse dashboard examples|React basics|canvas drawing in the browser|data visualisation methods|related work on warehouse automation",
"the dashboard layout sketches|the system architecture diagram|the use case diagram|the sequence diagram|the data flow diagram",
"the React project setup|the page layout and styles|the warehouse canvas|episode replay controls|loading of recorded episodes|the metrics panel|the result comparison charts|the scenario picker|the warehouse editor|layout checks in the editor|running a drawn layout|the information page|dashboard testing|the project README",
"the live floor page|the fleet canvas|the order queue table|dark mode and map colours|the demo script and project documents",
"the website redesign|the home page wording|the research page|screen checks of the website",
"the project report chapters|figures and screenshots for the report|the research paper|the architecture diagrams|proofreading of the documents|the Train live page checks"])}
stages=[("Studied and planned {}.","Understood what is needed for {}."),("Worked on {}.","Made progress on {} and noted what remained."),("Checked and refined {}.","Reviewed {} and made corrections.")]
read=[("Read introductory material on {}.","Learned the main ideas of {}."),("Made notes on {}.","Wrote down the points on {} that matter for the project."),("Discussed {} with the team and related it to the project.","Agreed how {} applies to our system.")]
for name,(skills,per) in T.items():
    rows=list(csv.reader(open(f'Diary_{name}.csv',encoding='utf-8-sig')))
    for (a,b),topics in zip(periods,per):
        t=topics.split('|')
        idx=[r for r in rows[1:] if a<=D.fromisoformat(r[0])<=b and not r[3]]
        n=len(idx); assert n<=3*len(t),(name,a,n,len(t))
        st=read if a==periods[0][0] else stages
        # spread days evenly over topics, in order
        seen={}
        for i,r in enumerate(idx):
            k=i*len(t)//n; j=seen.get(k,0); seen[k]=j+1
            if n<=len(t): j=1
            s,l=st[j]
            r[3]=s.format(t[k]); r[5]=skills; r[6]=l.format(t[k])
    assert all(r[3] for r in rows[1:])
    assert len({r[3] for r in rows[1:]})==len(rows)-1, name
    csv.writer(open(f'Diary_{name}.csv','w',newline='',encoding='utf-8-sig')).writerows(rows)
    print(name,len(rows)-1,'ok')

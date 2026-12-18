import csv, ast, re, openpyxl, zipfile, datetime as dt, sys
sys.stdout.reconfigure(encoding='utf-8')
src=open('fill.py',encoding='utf-8').read()
T=ast.literal_eval(src[src.index('T={')+2:src.index('stages=[')].strip())
d=open('detail.py',encoding='utf-8').read()
X={n:re.search(r'X\[\'%s\'\]="""(.*?)"""'%n,d,re.S).group(1).split('\n') for n in T}
fx=open('fix.py',encoding='utf-8').read()
follow=ast.literal_eval(fx[fx.index('follow={')+7:fx.index('prep={')].strip())
prep=ast.literal_eval(fx[fx.index('prep={')+5:fx.index('F={')].strip())
P=ast.literal_eval(re.search(r'periods=(\[.*\])',src).group(1).replace('D(','(')) 
P=[('%d-%02d-%02d'%a,'%d-%02d-%02d'%b) for a,b in P]
# (summary, learning) for each stage; {t} task, {d} scope
S={'read':[('Read introductory material on {t}, concentrating on {d}.','Learned the basic ideas of {t}.'),
           ('Made notes on {t}, covering {d}.','Have written points on {t} to use in design and the report.'),
           ('Discussed {t} with the team, including {d}.','Understood how {t} relates to our project.')],
   'work':[('Studied and planned {t}: {d}.','Understood what {t} needs before building it.'),
           ('Worked on {t}, dealing with {d}.','Gained practical understanding of {t}.'),
           ('Checked and refined {t}, looking at {d}.','Saw the value of reviewing {t} before moving on.')],
   'follow':[('Went back over {t} in the version already built: {d}.','Understood how the built version handles {t}.'),
             ('Followed up on {t} after the first build, concerning {d}.','Became more familiar with {t}.'),
             ('Re-checked {t} in the built version, looking at {d}.','Confirmed my understanding of {t}.')],
   'prep':[('Read up in preparation for {t}, on {d}.','Gathered background for {t}.'),
           ('Made preparatory notes towards {t}, on {d}.','Collected points to use when building {t}.'),
           ('Discussed ideas for {t} with the team, on {d}.','Got a clearer idea of what {t} should do.')]}
commit=re.compile(r'^(Set up|Submitted|Built|Ran|Fixed|Designed and built)\b')
for n,(skills,per) in T.items():
    rows=list(csv.reader(open(f'Diary_{n}.csv',encoding='utf-8-sig')))
    for pi,((a,b),topics) in enumerate(zip(P,per)):
        t=topics.split('|'); info=X[n][pi].split('|')
        idx=[r for r in rows[1:] if a<=r[0]<=b and not commit.match(r[3])]
        N=len(idx); assert len(t)<=N<=3*len(t),(n,a,N,len(t))
        keys=[i*len(t)//N for i in range(N)]; seen={}
        for r,k in zip(idx,keys):
            j=seen.get(k,0); seen[k]=j+1
            kind='read' if pi==0 else 'follow' if t[k] in follow[n] and r[0]>='2026-10-19' else 'prep' if t[k] in prep[n] else 'work'
            s,l=S[kind][j]; s=s.format(t=t[k],d=info[k])
            if keys.count(k)==1 and kind=='work': s=f'Planned and worked on {t[k]}: {info[k]}.'; l=f'Gained practical understanding of {t[k]}.'
            r[3]=s; r[6]=l.format(t=t[k])
    assert len({r[3] for r in rows[1:]})==len(rows)-1
    wb=openpyxl.load_workbook(f'Diary_{n}.xlsx'); ws=wb.active
    assert ws.max_row==len(rows)
    for i,r in enumerate(rows,1):
        assert str(ws.cell(i,1).value)[:10]==r[0]
        ws.cell(i,4).value=r[3]; ws.cell(i,7).value=r[6]
    wb.save(f'Diary_{n}.xlsx')
    csv.writer(open(f'Diary_{n}.csv','w',newline='',encoding='utf-8-sig')).writerows(rows)
    print(n,len(rows)-1)
    for r in rows[1:]:
        if n=='Goutam' and ('2026-08-24'<=r[0]<='2026-09-01' or '2026-10-17'<=r[0]<='2026-11-04'): print(r[0],r[3],'|',r[6])
with zipfile.ZipFile('VTU_Diaries.zip','w') as z:
    for n in T: z.write(f'Diary_{n}.xlsx')

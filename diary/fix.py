import csv, re, zipfile, openpyxl
follow={'Goutam':['the multi-robot fleet engine','order dispatch to the nearest robot','fleet battery management','the multi-agent environment'],
 'Prerana':['the fleet API routes','fleet session handling','streaming of the live floor'],
 'Srushti':['the live floor page','the fleet canvas','the website redesign']}
prep={'Goutam':['the live training design','the live training service','path trails of the training robots','testing of live training'],
 'Prerana':['the live training API tests'],'Srushti':[]}
F={'Studied and planned':('Went back over {t} in the version already built.','It covered {d}.','Understood how the built version handles {t}.'),
   'Worked on':('Followed up on {t} after the first build.','The follow-up concerned {d}.','Became more familiar with {t}.'),
   'Checked and refined':('Re-checked {t} in the built version.','The check looked at {d}.','Confirmed my understanding of {t}.')}
P={'Studied and planned':('Read up in preparation for {t}.','The reading related to {d}.','Gathered background for {t}.'),
   'Worked on':('Made preparatory notes towards {t}.','The notes related to {d}.','Collected points to use when building {t}.'),
   'Checked and refined':('Discussed ideas for {t} with the team.','The discussion related to {d}.','Got a clearer idea of what {t} should do.')}
for n in follow:
    rows=list(csv.reader(open(f'Diary_{n}.csv',encoding='utf-8-sig'))); count=0
    for r in rows[1:]:
        m=re.match(r'^(Studied and planned|Worked on|Checked and refined) (.+?)\. (?:The plan covers|The work dealt with|The check looked at) (.+)\.$',r[3])
        if not m: continue
        s,t,d=m.groups()
        tab=F if t in follow[n] else P if t in prep[n] else None
        if not tab or r[0]<'2026-10-19': continue
        a,b,c=tab[s]; r[3]=a.format(t=t)+' '+b.format(d=d); r[6]=c.format(t=t); count+=1
    csv.writer(open(f'Diary_{n}.csv','w',newline='',encoding='utf-8-sig')).writerows(rows)
    wb=openpyxl.load_workbook(f'Diary_{n}.xlsx'); ws=wb.active
    for i,r in enumerate(rows,1):
        for j in (4,7): ws.cell(i,j).value=r[j-1]
    wb.save(f'Diary_{n}.xlsx'); print(n,count)
    for r in rows[1:]:
        if r[0] in('2026-10-19','2026-11-02','2026-11-19','2026-12-02'): print(' ',r[0],r[3])
with zipfile.ZipFile('VTU_Diaries.zip','w') as z:
    for n in follow: z.write(f'Diary_{n}.xlsx')

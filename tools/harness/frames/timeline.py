"""/// Derive the complete private command log and the checks used by the Frames player."""
from evidence import PHASES,check,criteria,p
from phase_log import LABELS,NS,TITLES,Timeline

WORDS = dict(LABELS,**{
    'launch.first_frame':('Primeiro quadro','First frame','Primer cuadro'),
    'branches.same_origin':('Origens idênticas','Identical origins','Orígenes idénticos'),
    'branches.additivity':('Dez passos equivalem a um bloco','Ten steps match one block','Diez pasos equivalen a un bloque'),
    'entry':('Ponto inicial','Starting point','Punto inicial'),
    'step_resume_and_running_refusal':('Recusa durante execução','Refusal while running','Rechazo durante ejecución'),
    'step600.motion':('Movimento durante o avanço','Motion during the step','Movimiento durante el avance'),
    'refusals':('Contagens inválidas recusadas','Invalid counts rejected','Cantidades inválidas rechazadas'),
    'cross_navigation':('Duas confirmações até o cubo','Two confirmations reached Cube','Dos confirmaciones hasta el cubo'),
    'visible_steps':('Passos visíveis','Visible steps','Pasos visibles'),
})


class FramesTimeline(Timeline):
    """/// Emit only verified successes, with the actual request and acknowledgment times."""

    def passed(self,moment,key,phase=None,evidence=None):
        """/// Bind each required criterion to its observation on the native host clock."""
        if key.endswith('.exact_and_frozen'):
            n = key.split('.')[0][4:]
            words = (f'Avanço exato de {n}',f'Exact step of {n}',f'Avance exacto de {n}')
        else:
            words = WORDS[key]
        if phase:
            words = [a+' · '+b for a,b in zip(TITLES[phase],words,strict=True)]
        return self.add(moment,'check',ok=True,checkId=phase+'.'+key if phase else key,
                        what=words[0],whatEn=words[1],whatEs=words[2],
                        **(dict(evidence=evidence) if evidence else {}))

    def landmark(self,name,data,samples):
        """/// Require the pinned PPU instruction and Core progression through every landmark."""
        first,last = data['entry'],data['recovery'][-1]
        start,length,pc = {'boot':(0x34e28,2624,0x35160),'menu':(0x215020,240,0x215070),
                           'scene':(p.SPIN,216,p.SPIN+32)}[name]
        check(all(pc in s['executedPCs'] for s in samples if s['phase']==name),'missing executed PC')
        when = first['endNs']
        self.passed(when,'entry',name)
        before = self.passed(when,'identity.code',name,
                             dict(kind='code',expectedSha256=p.TEXT,actualSha256=p.TEXT,bytesCompared=p.SIZE))
        after = self.passed(last['endNs'],'identity.pc',name,
                            dict(kind='pc',value=pc,codeStart=start,codeEnd=start+length))
        check(0<first['elapsedUs']<last['elapsedUs'],'Core did not advance')
        self.passed(last['endNs'],'identity.counter',name,dict(kind='counter',before=first['elapsedUs'],
                    after=last['elapsedUs'],beforeEventId=before,afterEventId=after))
        for n,block in data['blocks'].items():
            self.passed(block['observations'][-1]['endNs'],f'step{n}.exact_and_frozen',name)
        self.passed(last['endNs'],'step_resume_and_running_refusal',name)
        self.passed(last['endNs'] if name!='scene' else samples[-1]['endNs'],'coverage_complete',name)
        if name=='scene':
            self.passed(when,'cross_navigation',name)
            self.passed(data['blocks']['600']['call']['end'],'step600.motion',name)
            self.passed(last['endNs'],'refusals',name)
            self.passed(samples[-1]['endNs'],'visible_steps',name)

    def build(self,reports):
        """/// Preserve the four launches and every successful step without stitching recordings."""
        active = reports['A2']
        for r in reports.values():
            for i,c in enumerate(r['calls']):
                if c['failed'] or c['name'] not in ('launch','pause','resume','step','tap'):
                    continue
                end = (c['end']-self.video['origin'])/NS
                kind = {'launch':'restart','tap':'input'}.get(c['name'],c['name'])
                fields = {}
                if kind=='step':
                    fields = dict(frames=c['count'],buttons=[],frame=c['before'],frameAfter=c['frame'])
                elif kind=='input':
                    fields = dict(buttons=['cross'],action='press',frames=4)
                self.add(c['begin'],kind,tEnd=end,**fields)
                if c.get('role')=='clip':
                    until = next(x for x in r['calls'][i+1:] if x['name'] in ('step','stop'))
                    self.add(c['end'],'state',frame=c['frame'],state='frozen',
                             tEnd=(until['begin']-self.video['origin'])/NS)
        self.passed(active['calls'][1]['end'],'launch.pinned_process')
        self.passed(active['calls'][4]['end'],'launch.first_frame')
        self.passed(active['samples'][0]['endNs'],'branches.same_origin')
        self.passed(active['samples'][1]['endNs'],'branches.additivity')
        for phase in PHASES:
            self.landmark(phase,active['phases'][phase],active['samples'])
        self.passed(active['calls'][-1]['end'],'cleanup.stop')
        ids = [e['checkId'] for e in self.events if e['type']=='check']
        check(sorted(ids)==sorted(criteria()['requiredChecks']),'Frames check roster')
        return sorted(self.events,key=lambda e:e['t'])

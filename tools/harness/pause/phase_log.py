"""/// Derive check events from verified PS3 game state and the original presentation timestamps."""
from verify_run import PHASES, base, check, criteria, p

NS = 1_000_000_000
LABELS = {
    'launch.pinned_process': ('Processo conferido','Process verified','Proceso verificado'),
    'running_before_pause': ('Jogo em execução','Game running','Juego en ejecución'),
    'pause_ack': ('Pausa confirmada','Pause acknowledged','Pausa confirmada'),
    'frozen_observations': ('Estado estável nas leituras','Stable across reads','Estado estable entre lecturas'),
    'coverage_complete': ('Memória exposta conferida','Exposed memory verified','Memoria expuesta verificada'),
    'pause_while_paused': ('Segunda pausa preservou o estado','Second pause preserved state','Segunda pausa sin cambios'),
    'visual_frozen': ('Imagem estável','Picture held steady','Imagen estable'),
    'resume_ack': ('Retomada confirmada','Resume acknowledged','Reanudación confirmada'),
    'resume_progress': ('Quadros avançaram','Frames advanced','Avanzaron los cuadros'),
    'visual_running_after_resume': ('Imagem em movimento','Picture moving','Imagen en movimiento'),
    'resume_while_running': ('Segunda retomada confirmada','Second resume acknowledged','Segunda reanudación confirmada'),
    'resume_running_progress': ('Execução continuou','Execution continued','Continuó la ejecución'),
    'ram_changed': ('RAM mudou','RAM changed','Cambió la RAM'),
    'identity.code': ('Código do jogo conferido','Game code matched','Código del juego verificado'),
    'identity.pc': ('Instrução do jogo executada','Game instruction executed','Instrucción del juego ejecutada'),
    'identity.counter': ('Relógio do jogo avançou','Game clock advanced','Avanzó el reloj del juego'),
    'scene.paused_picture_differs_between_phases': ('Imagens distintas nas pausas','Different paused images','Pausas con imágenes distintas'),
    'cleanup.stop': ('Processo encerrado','Process stopped','Proceso detenido'),
}
TITLES = {'boot':('Início','Boot','Inicio'),'menu':('Menu','Menu','Menú'),'scene':('Cubo','Cube','Cubo')}


def pictures(video, opening, closing, paused):
    """/// Demand the complete interior of each visual window, never a chosen subset."""
    a = opening['end']-video['origin']+200_000_000
    b = closing['begin']-video['origin']-100_000_000
    selected = [h for t,h in zip(video['grabs'],video['rgb'],strict=True) if a<=t<b]
    distinct = len(set(selected))
    changes = sum(x!=y for x,y in zip(selected,selected[1:]))
    if paused:
        check(len(selected)>=240 and distinct==1,'unstable or too short paused image')
    else:
        check(len(selected)>=90 and min(distinct,changes)>=10,'insufficient visible running progress')
    return selected, dict(startNs=a,endNs=b,count=len(selected),distinct=distinct,changes=changes)


def timing(video,report):
    """/// Check all real grab and packet times using the reviewed single-launch half-slot rule."""
    rule = base.capture_rule
    origin = video['origin']
    first = report['calls']
    check([c['name'] for c in first[:5]]==['bootstrap','launch','status','step','status'] and
          origin<=first[0]['begin'] and first[3]['frame']==1 and
          first[3]['end']<=video['bound']<=first[4]['begin'] and
          video['pid']==report['runtime']['pid'],'wrong surface or capture origin')
    rows = [dict(event=dict(id=str(i),type='note',t=(c['begin']-origin)/NS,tEnd=(c['end']-origin)/NS),
                 raw=dict(tool=c['name'],acknowledged=True)) for i,c in enumerate(first)]
    rows.insert(2,dict(event=dict(id='steady',type='note',t=(first[2]['begin']-origin)/NS,
                                  whatEn=rule.STEADY_NOTE_PREFIX_EN+'1')))
    passed, details = rule.capture_timing([t/NS for t in video['grabs']],[t/NS for t in video['packets']],
                                         video['progress'],0.,rows,True,True)
    check(passed,'capture timing failed '+str([k for k,v in details['terms'].items() if not v]))
    return details['terms']


class Timeline:
    """/// Project one reviewed generation into nonoverlapping states and the required 48 checks."""

    def __init__(self, video):
        """/// All event times are relative to the first grab, including pre-launch warmup."""
        self.video = video
        self.events = []
        self.windows = {}

    def add(self, moment, kind, **details):
        """/// Give each observation a unique stable ID before sorting by host time."""
        key = f'e{len(self.events)+1:06}'
        self.events.append(dict(id=key,t=(moment-self.video['origin'])/NS,type=kind,**details))
        return key

    def passed(self, moment, key, phase=None, evidence=None):
        """/// Emit localized labels only after the underlying validators succeeded."""
        words = LABELS[key]
        if phase:
            words = [a+' · '+b for a,b in zip(TITLES[phase],words,strict=True)]
        return self.add(moment,'check',ok=True,checkId=phase+'.'+key if phase else key,
                        what=words[0],whatEn=words[1],whatEs=words[2],
                        **(dict(evidence=evidence) if evidence else {}))

    def phase(self, name, calls, samples):
        """/// Link actual PC witnesses, observed Core microseconds and both visual windows."""
        resumes = [c for c in calls if c['name']=='resume']
        pauses = [c for c in calls if c['name']=='pause']
        run, resume, again, refusal_run = resumes
        pause, repeat, stop, final = pauses
        hold, still = pictures(self.video,pause,resume,True)
        motion, moving = pictures(self.video,resume,again,False)
        check(set(hold).isdisjoint(motion),'paused picture in motion window')
        self.windows[name] = dict(frozen=still,running=moving,pausedSha256=hold[0])
        for activation,deactivation in [(run,pause),(resume,stop),(refusal_run,final)]:
            self.add(activation['end'],'state',state='running',frame=activation['frame'],
                     tEnd=(deactivation['begin']-self.video['origin'])/NS)
        self.add(pause['end'],'state',state='frozen',frame=pause['frame'],
                 tEnd=(resume['begin']-self.video['origin'])/NS)
        for key,moment in [
            ('running_before_pause',pause['begin']),('pause_ack',pause['end']),
            ('frozen_observations',samples[5]['endNs']),('coverage_complete',samples[7]['endNs']),
            ('pause_while_paused',samples[6]['endNs']),('visual_frozen',resume['begin']),
            ('resume_ack',resume['end']),('resume_progress',again['begin']),
            ('visual_running_after_resume',again['begin']),('resume_while_running',again['end']),
            ('resume_running_progress',stop['begin']),('ram_changed',samples[7]['endNs'])]:
            self.passed(moment,key,name)
        code = dict(kind='code',expectedSha256=p.TEXT,actualSha256=p.TEXT,bytesCompared=p.SIZE)
        before = self.passed(samples[1]['endNs'],'identity.code',name,code)
        start, length, pc = {'boot':(0x34e28,2624,0x35160),'menu':(0x215020,240,0x215070),
                             'scene':(p.SPIN,216,p.SPIN+32)}[name]
        check(all(pc in sample['executedPCs'] for sample in samples),'missing executed PC')
        after = self.passed(samples[7]['endNs'],'identity.pc',name,
                            dict(kind='pc',value=pc,codeStart=start,codeEnd=start+length))
        a,b = samples[1]['elapsedUs'],samples[7]['elapsedUs']
        check(0<a<b,'no Core time progress')
        self.passed(samples[7]['endNs'],'identity.counter',name,
                    dict(kind='counter',before=a,after=b,beforeEventId=before,afterEventId=after))

    def build(self, report):
        """/// Translate every accepted navigation and control operation, keeping denials out of commands."""
        calls = report['calls']
        self.passed(calls[1]['end'],'launch.pinned_process')
        for call in calls:
            name = call['name']
            if name in ('pause','resume','step','tap') and not call['failed']:
                extra = {}
                if name in ('tap','step'):
                    extra = dict(frames=34 if name=='tap' else call['count'],
                                 buttons=['cross'] if name=='tap' else [])
                self.add(call['begin'],'step' if name=='tap' else name,
                         tEnd=(call['end']-self.video['origin'])/NS,**extra)
        for name in PHASES:
            self.phase(name,[c for c in calls if c['phase']==name],report['phases'][name]['samples'])
        check(self.windows['boot']['pausedSha256']!=self.windows['scene']['pausedSha256'],'same paused pictures')
        self.passed(calls[-1]['begin'],'scene.paused_picture_differs_between_phases')
        self.passed(calls[-1]['end'],'cleanup.stop')
        keys = [e['checkId'] for e in self.events if e['type']=='check']
        check(sorted(keys)==sorted(criteria()['requiredChecks']),'incomplete criteria')
        return sorted(self.events,key=lambda e:e['t'])

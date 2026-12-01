from pathlib import Path
import json, hashlib, datetime, re, subprocess, collections

ROOT=Path(r'D:\AQ')
MAIN=Path(r'C:\Users\LEGION\AppData\Local\Temp\aq-comprehensive-20261130-main')
REPORT=ROOT/'docs/reports/2026-11-30-comprehensive-audit.md'
OUTPUT=ROOT/'docs/reports/2026-11-30-comprehensive-audit.json'
EVIDENCE=ROOT/'docs/reports/2026-11-30-comprehensive-evidence'
data=json.loads((MAIN/'coverage-draft.json').read_text(encoding='utf-8'))
assert not data['summary']['initial_inventory_pending']
assert not data['summary']['all_pending']

changes=[]
missing=[]
for x in data['files']:
    p=ROOT/x['path']
    if not p.is_file():
        missing.append(x['path']);continue
    current=hashlib.sha256(p.read_bytes()).hexdigest()
    x['final_sha256']=current
    x['unchanged_at_final_verification']=current==x['sha256'].lower()
    if not x['unchanged_at_final_verification']:
        changes.append({'path':x['path'],'initial_sha256':x['sha256'],'final_sha256':current})

now=datetime.datetime.now(datetime.timezone.utc).isoformat()
integrity={'checked_at_utc':now,'files_checked':len(data['files']),
           'initial_477_files_checked':sum(x['initial_rg_inventory'] for x in data['files']),
           'initial_477_files_unchanged':sum(x['initial_rg_inventory'] and x.get('unchanged_at_final_verification',False) for x in data['files']),
           'changes':changes,'missing':missing}
(MAIN/'integrity-final.json').write_text(json.dumps(integrity,ensure_ascii=False,indent=2),encoding='utf-8')
assert not changes and not missing,(changes,missing)

text=REPORT.read_text(encoding='utf-8')
findings={}
for m in re.finditer(r'\*\*(A\d{2}) — (.+?) — (.+?)\*\*',text):
    findings[m[1]]={'id':m[1],'severity_and_scope':m[2],'title':m[3]}
for line in text.splitlines():
    m=re.match(r'^\| (A\d{2}) / ([A-Z]+) \| ([^|]+) \| (.*) \|$',line)
    if m:
        findings[m[1]]={'id':m[1],'severity_and_scope':m[2],
                        'location':m[3].strip(),'description':m[4].strip()}
assert set(findings)=={f'A{i:02}' for i in range(1,39)}, sorted(findings)

links=[];bad=[]
for m in re.finditer(r'(?<!!)\[[^\]\n]+\]\(([^)]+)\)',text):
    target=m[1]
    if '://' in target or target.startswith('#'):continue
    raw=target.split('#',1)[0]
    p=(REPORT.parent/raw).resolve()
    ok=p.exists()
    links.append({'target':target,'exists':ok})
    if not ok:bad.append(target)
# These two final outputs are created below in this same bounded operation.
planned_links={'2026-11-30-comprehensive-audit.json',
               '2026-11-30-comprehensive-evidence/main/verification-final.json'}
bad=[x for x in bad if x not in planned_links]
assert not bad,bad

status=subprocess.run(['git','-C',str(ROOT),'status','--porcelain=v1','--untracked-files=normal'],capture_output=True,check=True).stdout.decode('utf-8')
baseline=(MAIN/'git-status-before-report.txt').read_bytes()
baseline=baseline.decode('utf-16' if baseline.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-8-sig')
before=set(baseline.splitlines());after=set(status.splitlines())
delta={'added_status_lines':sorted(after-before),'removed_status_lines':sorted(before-after)}
allowed_prefixes=('?? docs/reports/2026-11-30-comprehensive-audit.',
                  '?? docs/reports/2026-11-30-comprehensive-evidence/')
unexpected_added=[s for s in delta['added_status_lines'] if not s.startswith(allowed_prefixes)]
assert not unexpected_added and not delta['removed_status_lines'],delta

resolution_path=MAIN/'critic-resolution.json'
critic=json.loads(resolution_path.read_text(encoding='utf-8')) if resolution_path.exists() else {'status':'pending'}
assert critic.get('status')!='pending','Independent critic closure is still required.'

source=[x for x in data['files'] if x['initial_rg_inventory'] and Path(x['path']).suffix in ['.py','.cpp','.h','.html','.snapshot']]
assert len(source)==208 and all(x['semantic_review'] for x in source)
data.update({
 'completed_at_utc':now,
 'verdict':'NOT_READY_FOR_ACCEPTANCE_OR_DEPLOYMENT_AGAINST_CURRENT_COMMITMENTS',
 'report':REPORT.relative_to(ROOT).as_posix(),
 'evidence_base':EVIDENCE.relative_to(ROOT).as_posix(),
 'source_coverage':{'files':len(source),'lines':sum(x.get('lines') or 0 for x in source),
                    'all_semantically_read_or_equivalence_reviewed':True,
                    'unread_source_files':[],
                    'warning':'Source equivalence coverage is not represented as a direct front-to-back read of each duplicate.'},
 'findings':[findings[k] for k in sorted(findings)],
 'fresh_validation':{
    'pytest':{'passed':802,'failed':4,'skipped':0,'warnings':3,'seconds':716.71,
              'evidence':'main/pytest.xml','quality_failures':3,'timing_failures':1},
    'timing_focused_recheck':{'passed':1,'seconds':3.53,'evidence':'main/timing-recheck.log'},
    'release_quality':{'exit_code':1,'M1_quality_passed':False,'M1_failed_gates':4,
                       'evidence':'main/artifact-verification.json'},
    'esp32s3_pinned_platformio_build':{'passed':True,'physical_board_test':False,
                                      'evidence':'firmware/hardware-build-result.json'},
    'native_cpp_executables':{'built':8,'passed':5,'assertion_failed':3},
    'firmware_contract_cases':{'passed':35,'additional_malformed_cases_passed':54},
    'onnx_integrity':{'checked':9,'full_check_passed':9},
    'csv_disk_parse':{'files':31,'rows_including_copies':2160896,'malformed_row_width':0},
    'archive_parse':{'CSV_members':5,'dictionary_DOCX_paragraphs_read':68},
    'joblib_structure':{'files':21,'quality_recertified':False},
    'single_station_holdout_reproduction':{'windows':2254,'MAE':14.318300247192383,
                                          'R2':0.4283485067492565,'interval_coverage':0.6948572907423839},
 },
 'integrity':integrity,
 'git_status_delta':delta,
 'independent_critic':critic,
 'limitations':[
    'No physical sensors, power measurement, target reboot/deep sleep, Pi5 field deployment or long-term sensor calibration.',
    'No training, optimizer steps, production code/model/data replacement, Git commit/reset or external publication.',
    'Internal .agents histories/scratch files and saved auxiliary review diffs have machine inspection only, not full semantic reading.',
    'Vendored external_refs, SDK/.pio, caches, .git and graph-index internals are not treated as authored product source.',
    'Office text was reviewed from complete extracted content; Office layout, all embedded images/hidden content and Excel recalculation are not certified.',
    'Large numeric arrays, CSV cells, tensors and hashes received structured machine checks; not manual interpretation of each scalar.',
    'Historical reports/snapshots are version-scoped and are not accepted as fresh validation or field quality.',
    'Chromium was exercised; Firefox/Safari/screen-reader behavior was not tested.',
    'GitNexus candidate/walk limits and duplicated snapshot symbols prevent zero-hit completeness inference.',
 ],
})
OUTPUT.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
final_status=subprocess.run(['git','-C',str(ROOT),'status','--porcelain=v1','--untracked-files=normal'],capture_output=True,check=True).stdout.decode('utf-8')
after=set(final_status.splitlines())
delta={'added_status_lines':sorted(after-before),'removed_status_lines':sorted(before-after)}
unexpected_added=[s for s in delta['added_status_lines'] if not s.startswith(allowed_prefixes)]
assert not unexpected_added and not delta['removed_status_lines'],delta
head_now=subprocess.run(['git','-C',str(ROOT),'rev-parse','HEAD'],capture_output=True,check=True).stdout.decode('ascii').strip()
assert head_now==data['head'],head_now
data['git_status_delta']=delta
OUTPUT.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
for x in links:
    if x['target'] in planned_links:x['exists']=True
verification={'checked_at_utc':now,'report_utf8_decoded':True,'manifest_JSON_parsed':True,
              'finding_ids_38_complete':True,'source_files_208_accounted_for':True,
              'initial_477_hashes_unchanged':integrity['initial_477_files_unchanged']==477,
              'all_recorded_input_hashes_unchanged':not changes and not missing,
              'local_report_links':links,'broken_links':bad,
              'git_status_delta':delta,'unexpected_product_status_changes':unexpected_added}
json.loads(OUTPUT.read_text(encoding='utf-8'))
(MAIN/'verification-final.json').write_text(json.dumps(verification,ensure_ascii=False,indent=2),encoding='utf-8')
(EVIDENCE/'main/verification-final.json').write_text(json.dumps(verification,ensure_ascii=False,indent=2),encoding='utf-8')
assert all((REPORT.parent/x['target'].split('#',1)[0]).resolve().exists() for x in links)
print(json.dumps({'manifest':str(OUTPUT),'files':len(data['files']),'findings':len(findings),
                  'original_files_unchanged':integrity['initial_477_files_unchanged'],
                  'all_input_files_unchanged':len(data['files'])-len(changes)-len(missing),
                  'links_checked':len(links),'git_status_delta':delta},ensure_ascii=False,indent=2))

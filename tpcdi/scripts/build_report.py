"""Build the PDF and plots from retained measurements, never invented timings."""
import argparse,json,os,statistics,math,re,csv
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
os.environ.setdefault('MPLCONFIGDIR',str(ROOT/'results/mplconfig'))
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet,ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,PageBreak,Image,KeepTogether
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from xml.sax.saxutils import escape


def build(manifest_path,out):
 manifest=json.loads(manifest_path.read_text())
 unit_path=ROOT/'results/final_unit_tests.log'
 if not unit_path.exists():unit_path=ROOT/'evidence/provenance/final_unit_tests.log'
 unit_log=unit_path.read_text()
 unit_count=int(re.search(r'Ran (\d+) tests',unit_log).group(1))
 if not unit_log.rstrip().endswith('OK'):raise ValueError('Final unit tests did not pass')
 if not manifest['completed']:raise ValueError('Benchmark manifest is incomplete')
 runs=[r for r in manifest['runs'] if not r['warmup']]
 scales=manifest['scales'];raw={s:[] for s in scales};summaries=[]
 clock_review=[]
 for r in runs:
  evidence=json.loads((manifest_path.parent/r['report']).read_text())
  if not evidence['completed'] or not evidence['required_source_checks_passed'] or not all(b['passed'] for b in evidence['batches']):raise ValueError('Unvalidated measurement')
  mono=[b['commit_and_validation_inclusive_seconds'] for b in evidence['batches']]
  if min(mono)<=0 or sum(mono)>r['wall_seconds']+2:raise ValueError('Invalid monotonic phase timing')
  utc=r['phase_metrics']['pcr_elapsed_seconds']
  clock_review.append({'report':r['report'],'utc_phase_seconds':utc,'monotonic_phase_seconds':mono,'discrepancy':any(abs(u-t)>max(5,t*.1) for u,t in zip(utc,mono))})
  raw[r['scale']].append((r,evidence))
 if any(len(raw[s])!=manifest['repetitions'] for s in scales):raise ValueError('Missing measured repetitions')
 versions=[json.dumps(r['code_sha256'],sort_keys=True) for r in runs]
 if len(set(versions))!=1:raise ValueError('Measured runs used different code versions')
 out.mkdir(exist_ok=True,parents=True);plots=out/'figures';plots.mkdir(exist_ok=True)
 (out/'clock_review.json').write_text(json.dumps(clock_review,indent=2)+'\n')
 for s in scales:
  group=raw[s];phase=np.array([[b['commit_and_validation_inclusive_seconds'] for b in evidence['batches']] for _,evidence in group])
  summaries.append({'timing_basis':'Recorded monotonic commit/validation-inclusive phase duration','scale':s,'relative':s/max(scales),'n':len(group),'median_seconds':np.median(phase,axis=0).tolist(),
    'min_seconds':phase.min(axis=0).tolist(),'max_seconds':phase.max(axis=0).tolist(),
    'source_rows':group[0][0]['phase_metrics']['source_rows'],
    'database_bytes':max(r['database_bytes'] for r,_ in group),
    'peak_process_rss_bytes':max(e['peak_process_rss_bytes'] for _,e in group),
    'source_bytes':json.loads(((ROOT/'results'/('inventory_sf%d.json'%s)) if (ROOT/'results'/('inventory_sf%d.json'%s)).exists() else ROOT/'evidence/inventory'/('inventory_sf%d.json'%s)).read_text())['total_bytes'],
    'raw_audit_findings':group[0][1]['extended_audit']['failures'],
    'extended_audit_rows':len(group[0][1]['extended_audit']['checks']),
    'checks_per_batch':[len(b['checks']) for b in group[0][1]['batches']],
    'selected_audit_checks':len(group[0][1]['audit_counts']['checks']),
    'direct_audit_counts_all_match':group[0][1]['audit_counts']['passed'],
    'source_reconciliation':group[0][1]['source_reconciliation'],
    'counts':group[0][1]['batches'][-1]['counts']})
 (out/'benchmark_summary.json').write_text(json.dumps(summaries,indent=2)+'\n')
 with (out/'benchmark_summary.csv').open('w',newline='') as stream:
  writer=csv.writer(stream);writer.writerow(['scale','relative_scale','phase','median_seconds','min_seconds','max_seconds','logical_source_rows','observed_median_rows_per_second','source_bytes','database_bytes','peak_rss_bytes'])
  for item in summaries:
   for i,phase in enumerate(['historical','update1','update2']):
    writer.writerow([item['scale'],item['relative'],phase,item['median_seconds'][i],item['min_seconds'][i],item['max_seconds'][i],item['source_rows'][i],item['source_rows'][i]/item['median_seconds'][i],item['source_bytes'],item['database_bytes'],item['peak_process_rss_bytes']])
 plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False,'figure.dpi':150,'savefig.bbox':'tight'})
 x=np.arange(len(scales));labels=['SF%d'%s for s in scales];palette=['#176383','#159184','#efb34d']
 def save(fig,name):
  fig.savefig(plots/(name+'.png'));fig.savefig(plots/(name+'.pdf'));plt.close(fig)
 fig,ax=plt.subplots(figsize=(7.1,3.3));med=np.array([s['median_seconds'] for s in summaries]);lo=np.array([s['min_seconds'] for s in summaries]);hi=np.array([s['max_seconds'] for s in summaries])
 ax.bar(x,med[:,0],color=palette[0],width=.58,yerr=np.array([med[:,0]-lo[:,0],hi[:,0]-med[:,0]]),capsize=4)
 ax.set_xticks(x,labels);ax.set_ylabel('Historical load (seconds)');ax.set_title('Historical load: median and measured range');ax.grid(axis='y',alpha=.15);ax.set_axisbelow(True)
 save(fig,'historical_runtime')
 fig,ax=plt.subplots(figsize=(7.1,3.3))
 for i in (1,2):
  dx=x+(i-1.5)*.32;ax.bar(dx,med[:,i],width=.30,color=palette[i],label='Incremental update %d'%i,yerr=np.array([med[:,i]-lo[:,i],hi[:,i]-med[:,i]]),capsize=3)
 ax.set_xticks(x,labels);ax.set_ylabel('Incremental phase (seconds)');ax.set_title('Incremental updates: median and measured range');ax.legend(frameon=False);ax.grid(axis='y',alpha=.15);ax.set_axisbelow(True);save(fig,'incremental_runtime')
 fig,ax=plt.subplots(figsize=(7.1,3.3))
 for i,(key,label) in enumerate([('source_bytes','Generated source files'),('database_bytes','Final warehouse'),('peak_process_rss_bytes','Peak process RSS')]):
  ax.bar(x+(i-1)*.25,[s[key]/1024**3 for s in summaries],width=.23,color=palette[i],label=label)
 ax.set_xticks(x,labels);ax.set_ylabel('GiB');ax.set_title('Storage and process memory (different resources)');ax.legend(frameon=False,fontsize=8);ax.grid(axis='y',alpha=.15);ax.set_axisbelow(True);save(fig,'resource_use')
 font=Path(matplotlib.get_data_path())/'fonts/ttf'
 pdfmetrics.registerFont(TTFont('DejaVu',str(font/'DejaVuSans.ttf')));pdfmetrics.registerFont(TTFont('DejaVuBold',str(font/'DejaVuSans-Bold.ttf')))
 styles=getSampleStyleSheet()
 for name in ('Normal','BodyText','Heading1','Heading2','Title'):
  styles[name].fontName='DejaVu';styles[name].leading=15
 styles['BodyText'].fontSize=9.6;styles['BodyText'].spaceAfter=9;styles['BodyText'].leading=14
 styles['Heading1'].fontName='DejaVuBold';styles['Heading1'].fontSize=17;styles['Heading1'].leading=22;styles['Heading1'].textColor=colors.HexColor('#154b61');styles['Heading1'].spaceAfter=14
 styles['Heading2'].fontName='DejaVuBold';styles['Heading2'].fontSize=11;styles['Heading2'].leading=16;styles['Heading2'].spaceBefore=10
 styles.add(ParagraphStyle(name='SmallText',fontName='DejaVu',fontSize=8,leading=11,spaceAfter=7))
 styles.add(ParagraphStyle(name='CodeText',fontName='Courier',fontSize=7.6,leading=11,spaceAfter=8))
 story=[]
 def para(text,style='BodyText'):story.append(Paragraph(escape(str(text)),styles[style]))
 def heading(text):para(text,'Heading1')
 def table(rows,widths=None):
  data=[[Paragraph(escape(str(cell)),styles['SmallText']) for cell in row] for row in rows]
  t=Table(data,colWidths=widths,repeatRows=1,hAlign='LEFT');t.setStyle(TableStyle([
   ('BACKGROUND',(0,0),(-1,0),colors.HexColor('#e5f0f3')),('VALIGN',(0,0),(-1,-1),'TOP'),
   ('LINEBELOW',(0,0),(-1,0),.7,colors.HexColor('#176383')),('LINEBELOW',(0,-1),(-1,-1),.4,colors.lightgrey),
   ('LEFTPADDING',(0,0),(-1,-1),7),('RIGHTPADDING',(0,0),(-1,-1),7),('TOPPADDING',(0,0),(-1,-1),6),('BOTTOMPADDING',(0,0),(-1,-1),5)]))
  story.append(t);story.append(Spacer(1,7*mm))
 def picture(name):story.append(Image(str(plots/(name+'.png')),width=172*mm,height=80*mm));story.append(Spacer(1,3*mm))
 hardware_path=ROOT/'results/hardware.json'
 if not hardware_path.exists():hardware_path=ROOT/'evidence/provenance/hardware.json'
 hardware=json.loads(hardware_path.read_text());first=raw[scales[0]][0][1]
 para('DATA WAREHOUSING / GROUP PROJECT / PART II','SmallText');story.append(Spacer(1,12*mm))
 heading('Implementing the TPC-DI data integration workload with Python and DuckDB')
 para('Implementation, correctness evidence and four-scale performance measurements','Heading2')
 para('Course implementation based on TPC-DI 1.1.0. This document does not claim an audited or certified TPC result.')
 heading('1. Purpose and scope')
 para('The project implements the data integration workload of a retail brokerage: historical loading followed by two incremental updates. Unlike Part I, which measured analytical TPC-DS queries, Part II measures extraction, transformation, history maintenance and loading. TPC-DS source data is not reused. The existing repository is reused as the project workspace.')
 para('Official DIGen 1.1.0 source files are processed at four scales. The warehouse contains the 20 specified target tables, including the Audit table. '+str(unit_count)+' focused regression tests, per-batch internal checks and selected source audit count checks complement a broader community port of the Appendix-A audit. Remaining audit discrepancies are reported explicitly.')
 table([['Environment','Recorded value'],['Machine',hardware.get('machine_name','')+' / '+hardware.get('chip_type','')],['Installed memory',hardware.get('physical_memory','')],['Software','Python '+first['python_version']+'; DuckDB '+first['duckdb_version']],['Generator','DIGen 1.1.0 with Java 8 (local Zulu JRE)'],['Execution settings',str(first['threads'])+' DuckDB threads; '+first['memory_limit']+' memory limit'],['Platform',first['platform']]], [45*mm,127*mm])
 story.append(PageBreak());heading('2. Data model and implementation')
 para('The source specification defines delimited text, CSV, XML and fixed-width FINWIRE files [1]. Typed DuckDB readers load the delimited sources. Python handles XML patch semantics and the variable FINWIRE record layouts. SQL performs bulk joins, aggregation, window calculations and final insertion.')
 table([['Component','Implementation'],['Static reference data','DimDate, DimTime, Industry, StatusType, TaxRate and TradeType are loaded in Batch1. Brokers are filtered from HR job code 314.'],['Historical dimensions','Company, Security, Customer and Account retain daily SCD2 versions with independent surrogate keys.'],['Trade state','One DimTrade row per TradeID; later changes retain creation-time dimension references and the original creation BatchID.'],['Facts','Daily cumulative cash, holdings linked to closing trades, market history and customer security watches.'],['Operational data','DImessages contains alerts, status messages, 24 validation counts per phase and phase completion records. Audit preserves generated audit values.']], [41*mm,131*mm])
 para('History ranges use EffectiveDate <= event date < EndDate. Current versions end on 9999-12-31. Multiple changes for one natural key on one day merge into one final daily version. Customer version changes propagate to associated account versions; company changes propagate to referencing security versions.')
 para('XML fields absent from an update retain their value, while explicit empty fields become NULL. Customer phones, gender, tax descriptions and prospect marketing tags follow the transformation rules. Demographic enrichment is applied only to the appropriate customer versions.')
 para('Currency is stored as exact DECIMAL values. Ratios use integer arithmetic and explicit cent rounding, avoiding DuckDB decimal division returning an approximate floating-point result. Market windows partition by natural symbol across surrogate-key changes, exclude the same date a year earlier, and choose the earliest date when high or low prices tie.')
 para('Modules are separated into schema.py, common.py, finwire.py, customers.py, facts.py, validate.py and phases.py. Each batch executes as one transaction; failed internal validation aborts that batch.')
 story.append(PageBreak());heading('3. Correctness checks and audit findings')
 checks=summaries[0]['checks_per_batch'];selected=summaries[0]['selected_audit_checks']
 para('Each measured run executes '+('/'.join(map(str,checks)))+' internal checks in Batch1/2/3 respectively and retains '+str(selected)+' direct source-audit comparisons after loading all audit files. Ten count comparisons must match directly. DOB alert counts must match an independent scan of actual source dates; any differing generated DOB counter remains a failed raw comparison. They cover surrogate references, SCD2 continuity, current-parent references, uniqueness, complete market/holding input counts, watch activations, final trade state and cumulative cash totals. A separate connection checks committed snapshots during loading.')
 para(str(unit_count)+' regression tests cover same-day SCD2 merging and expiration, insert-then-update CDC within one batch, XML empty versus missing fields, phone formatting, cent-rounding boundaries, balance carry-forward across surrogate changes, calendar-year price windows, preservation of original trade references, and watch cancellation across historical surrogate keys.')
 para('The broader audit is a community DuckDB port, with its source and MIT license retained [3]. It is not an authenticated retrieval of the original TPC appendices. The exact raw query and all returned failures are kept. Full reference-result comparison and TPC qualification have not been performed.')
 findings=summaries[-1]['raw_audit_findings']
 table([['Raw audit finding','Interpretation retained in the report'],['Customer tier alerts, historical batch','The shipped generator audit counts invalid tier events only under NEW. The implementation also logs explicitly invalid UPDCUST values, following clause 4.5.4.4. Source-derived reconciliation records both counts.'],['Customer history row-count minimum','The source minimum can count multiple events for one customer on the same day while its C_ID_HIST correction is zero. Clause 4.4.1.5 requires one daily version. Independent source key/day counts reconcile the actual target count.'],['DOB counter versus source dates','At SF12 each incremental audit reports one too-old DOB, although a direct date-only scan finds no invalid DOB in either source file. Alert correctness is checked against source dates and the differing audit counter is retained as a failure.'],['Trade date window, earlier creation batches','Clause 4.6.7.2 preserves the creation BatchID when a trade is closed later. The raw audit compares the closing date to that creation batch window, so cross-batch closures are reported as mismatches.']], [49*mm,123*mm])
 table([['Scale','Returned audit rows','Non-OK rows']]+[['SF'+str(s['scale']),s['extended_audit_rows'],len(s['raw_audit_findings'])] for s in summaries],[40*mm,66*mm,66*mm])
 para('These explanations do not convert the raw audit into a pass. The evidence includes the raw failed rows and a source-based reconciliation. A lecturer can review the interpretation against the specification and generator configuration. Any additional unexplained finding stops the benchmark driver for review.')
 story.append(PageBreak());heading('4. Experimental design')
 para('Candidate SF6 and SF48 data contained watch activations before the relevant first FINWIRE SEC posting (551 and 207 respectively). Strict temporal-reference checks rejected SF48 and independent raw-source diagnostics identified both cases. SF3, SF8, SF12 and SF24 had zero such raw-date violations. Excluded candidate evidence is retained; no input dates or missing dimension history were fabricated.')
 para('The selected reference is SF'+str(max(scales))+'. It is the largest scale tested within this project\'s retained-data, temporary-storage and time budget, rather than a claim about the machine\'s absolute physical maximum. Smaller scales are exact fractions of that reference. A 12 GiB free-disk reserve is enforced by the benchmark controller. Earlier capacity testing was excluded from measurements.')
 table([['Scale','Relative size','Source files (GiB)','Batch1 source rows']]+[['SF'+str(s['scale']),format(s['relative'],'.3f'),format(s['source_bytes']/1024**3,'.3f'),format(s['source_rows'][0],',')] for s in summaries],[25*mm,32*mm,53*mm,62*mm])
 para('Each scale uses '+str(manifest['warmups'])+' warm-up run followed by '+str(manifest['repetitions'])+' measured runs, sequentially, with a fresh database for every run. Source generation is outside the measurement interval. Generated files are reused; operating-system file caches are not forcibly cleared, so this is a warm-cache experiment, not a cold-start comparison.')
 para('Primary phase durations use the recorded monotonic performance-counter interval for every run: from batch work starting to completion of validation, commit, the post-commit visibility read and checkpoint. The same definition is applied to all scales. Internal checks and observer overhead are included. UTC completion records are retained as audit evidence, but a detected wall-clock discontinuity makes them unsuitable for the primary time comparison. Charts show medians and the observed minimum-to-maximum range, not confidence intervals. No statistical significance claim is made.')
 para('DIGen\'s reported logical source row counts are used for throughput, rather than counting physical XML lines. The report retains observed rows per second separately from the specification\'s incremental formula, which divides by max(elapsed seconds, 1800). The geometric-mean formula is retained as a labelled illustration only, because this course run is not an official TPC result.')
 para('Completed smaller-scale raw sources may be removed between scale runs after their generator reports and file inventories are preserved. This reduces disk pressure without changing or filtering data during any measured run. All measured runs use the same code hashes, four threads and a '+first['memory_limit']+' DuckDB memory limit. ASOF nested-loop fallback is disabled for bulk market/EPS joining. This changes the execution strategy without changing the lookup rule. Intermediate tables are dropped when no longer needed to reduce temporary memory pressure.')
 story.append(PageBreak());heading('5. Measured execution time')
 picture('historical_runtime');picture('incremental_runtime')
 table([['Scale','Historical median (s)','Update1 median (s)','Update2 median (s)']]+[['SF'+str(s['scale'])]+[format(v,'.3f') for v in s['median_seconds']] for s in summaries],[25*mm,49*mm,49*mm,49*mm])
 ratio=summaries[-1]['median_seconds'][0]/summaries[0]['median_seconds'][0]
 para('Between the smallest and largest measured scales, the historical median changes by '+format(ratio,'.2f')+'x. This comparison describes the recorded experiment; it does not establish a general complexity bound. Incremental durations include prospect handling and validation in addition to the newly changed transaction records.')
 story.append(PageBreak());heading('6. Observed throughput')
 para('Throughput uses the generator-reported logical input count divided by phase elapsed time. The table uses the median phase duration from the measured repetitions. It is an observed course measurement, not an official TPC-DI rating.')
 table([['Scale','Historical rows/s','Update1 rows/s','Update2 rows/s']]+[['SF'+str(s['scale'])]+[format(n/t,',.1f') for n,t in zip(s['source_rows'],s['median_seconds'])] for s in summaries],[25*mm,49*mm,49*mm,49*mm])
 para('For completeness, the specification uses a minimum 1800-second denominator for each incremental throughput. Because these course updates are shorter than that interval, capped incremental rates are much lower than observed rates. The following values apply that denominator rule to the same median durations; they do not assert that the other requirements of an official TPC result have been met.')
 table([['Scale','Capped Update1 rows/s','Capped Update2 rows/s']]+[['SF'+str(s['scale']),format(s['source_rows'][1]/max(s['median_seconds'][1],1800),'.3f'),format(s['source_rows'][2]/max(s['median_seconds'][2],1800),'.3f')] for s in summaries],[32*mm,70*mm,70*mm])
 para('A measured SF24 run had UTC phase intervals of 537.716/38.235/9.727 seconds, while its recorded monotonic phase intervals were 75.197/9.216/9.736 seconds and the entire controller run took 262.347 seconds. Thus the UTC intervals cannot represent elapsed time consistently. The report uses monotonic intervals for every observation, retains the original records unchanged and includes clock_review.json; no individual duration is fabricated or silently substituted.')
 para('All throughput counts come directly from unmodified digen_report.txt files. They include the logical records defined by DIGen and must not be reconstructed by summing physical lines across XML, audit files and data files. Input counts, timing boundaries and individual observations remain available in the raw evidence.')
 para('Median durations and observed ranges describe this small experiment. Differences may reflect caching, operating-system activity, memory pressure and spill behavior as well as workload size. The study does not infer a statistically significant ranking between different systems.')
 story.append(PageBreak());heading('7. Resource use and reproducibility')
 picture('resource_use')
 para('Source storage, database storage and process resident memory are different resources and are shown separately. Peak RSS is the operating system\'s high-water mark for the whole Python/DuckDB process. The DuckDB memory limit does not cap Python objects or total RSS. Temporary spill space is needed in addition to the final warehouse file.')
 table([['Scale','Warehouse (GiB)','Peak process RSS (GiB)']]+[['SF'+str(s['scale']),format(s['database_bytes']/1024**3,'.3f'),format(s['peak_process_rss_bytes']/1024**3,'.3f')] for s in summaries],[32*mm,70*mm,70*mm])
 para('The submission includes source code, explicit dependencies, the report, charts, raw JSON/log evidence, generator reports, code hashes and source provenance. It excludes the proprietary PDGF distribution, raw data, virtual environments and generated warehouses. The generator is obtained directly from TPC by the reproducing user, who accepts its license.')
 para('To reproduce on macOS or Linux (or Windows through WSL), install Python 3.9 or later and Java 8. Extract the official tools ZIP using scripts/setup_generator.py, review the PDGF license, and accept it in an interactive terminal. Then run the reproduction command below from tpcdi/. See README.md for the complete sequence.')
 para('bash reproduce.sh --java /path/to/java8/bin/java --run-id lecturer_run --cleanup-sources','CodeText')
 para('Generation and benchmark drivers refuse to overwrite existing source directories or database files. Earlier repeat databases are disposable and removed only by the invocation that created them; the final measured warehouse at each scale is retained. The lecturer should expect elapsed times to differ on other hardware.')
 story.append(PageBreak());heading('8. Interpretation, limitations and references')
 para('The implementation processes all three official data batches at four scales and supplies repeatable course measurements. Internal invariants and selected source-count checks are distinct from the broader audit. The raw broader audit remains unsuccessful on the documented specification/generator differences. Results are not labelled fully TPC-conformant, certified, audited, or price/performance qualified.')
 para('Remaining limitations include the community provenance of the audit port, absence of official expected-result comparison, a custom committed-snapshot visibility observer, limited repetition count, warm operating-system caches and execution on one machine. The optional ETL Docker image is supplied as a convenience; the recorded measurements use the host Python environment. Docker build verification on this host was blocked by a credential/keychain error.')
 para('The deliverable is intended to make those choices reviewable: every measured phase, input count, validation outcome and failure is retained, and the report can be rebuilt from the stored manifest.')
 para('[1] Transaction Processing Performance Council. TPC Benchmark DI, Standard Specification, Version 1.1.0, November 2014. https://www.tpc.org/tpc_documents_current_versions/pdf/tpc-di_v1.1.0.pdf','SmallText')
 para('[2] DuckDB project. DuckDB documentation and DuckDB Python package, version 1.4.3. https://duckdb.org/docs/stable/','SmallText')
 para('[3] Mimoune Djouallah. tpcdi, sequential SQL validation port, MIT license; headers trace Appendix A/B to shannon-barrow/databricks-tpc-di. https://github.com/djouallah/tpcdi . Exact retrieval URLs and hashes are in sql/validation/source_provenance.json.','SmallText')
 para('[4] Azul Systems. Zulu Community Availability Java 8 runtime. https://docs.azul.com/core/install/metadata-api . Runtime archive checksum and package metadata are retained in the evidence.','SmallText')
 para('TPC-DI is a trademark of the Transaction Processing Performance Council. No TPC endorsement is implied.','SmallText')
 def page(canvas,doc):
  canvas.saveState();canvas.setStrokeColor(colors.HexColor('#b9ccd3'));canvas.line(19*mm,282*mm,191*mm,282*mm)
  canvas.setFont('DejaVu',7);canvas.setFillColor(colors.HexColor('#48636e'));canvas.drawString(19*mm,285*mm,'TPC-DI / Python and DuckDB / Course project')
  canvas.drawRightString(191*mm,12*mm,str(doc.page));canvas.restoreState()
 pdf=out/'TPCDI_Report.pdf'
 doc=SimpleDocTemplate(str(pdf),pagesize=A4,rightMargin=19*mm,leftMargin=19*mm,topMargin=24*mm,bottomMargin=20*mm,title='TPC-DI Implementation and Measurements',author='Project team')
 doc.build(story,onFirstPage=page,onLaterPages=page)
 print('Report:',pdf)
 return summaries

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('manifest',type=Path);p.add_argument('--output',type=Path,default=ROOT/'deliverables')
 a=p.parse_args();build(a.manifest.resolve(),a.output.resolve())

"""One bounded Windows folder picker, owned only by this local Studio."""
import base64,json,os,subprocess,threading,time,uuid
LOCK=threading.RLock()
STATE=None
PROCESS=None
SCRIPT=r'''Add-Type -AssemblyName System.Windows.Forms
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$dialog = New-Object System.Windows.Forms.FolderBrowserDialog
$dialog.Description = 'Select the song folder containing audio and TXT or SRT lyrics'
$dialog.ShowNewFolderButton = $false
$dialog.RootFolder = [System.Environment+SpecialFolder]::MyComputer
if ($env:MP4MTV_PICKER_INITIAL -and (Test-Path -LiteralPath $env:MP4MTV_PICKER_INITIAL -PathType Container)) { $dialog.SelectedPath = $env:MP4MTV_PICKER_INITIAL }
$owner = New-Object System.Windows.Forms.Form
$owner.TopMost = $true
$owner.ShowInTaskbar = $false
$owner.Opacity = 0
$owner.Width = 1
$owner.Height = 1
$owner.Show()
try {
  $result = $dialog.ShowDialog($owner)
  if ($result -eq [System.Windows.Forms.DialogResult]::OK) {
    @{status='selected';path=$dialog.SelectedPath} | ConvertTo-Json -Compress
  } else { @{status='cancelled'} | ConvertTo-Json -Compress }
} finally { $dialog.Dispose(); $owner.Close(); $owner.Dispose() }
'''

def public():return {k:v for k,v in STATE.items() if k!='cancel'}
def start(initial_directory=None):
 global STATE
 with LOCK:
  if STATE and STATE['status'] in ['starting','open']:raise ValueError('A folder picker is already open. Select a folder or cancel it first.')
  if os.name!='nt':raise ValueError('Native folder selection requires the local Windows Studio host.')
  STATE={'id':uuid.uuid4().hex,'status':'starting','created':time.time(),'cancel':False,'initial_directory':initial_directory}
  threading.Thread(target=worker,args=(STATE['id'],),daemon=True).start();return public()
def worker(id):
 global PROCESS
 process=None
 try:
  command=base64.b64encode(SCRIPT.encode('utf-16le')).decode('ascii')
  executable=os.path.join(os.environ.get('SystemRoot',r'C:\Windows'),'System32','WindowsPowerShell','v1.0','powershell.exe')
  with LOCK:
   if STATE['id']!=id or STATE['cancel']:return
   environment=os.environ.copy();environment['MP4MTV_PICKER_INITIAL']=STATE.get('initial_directory') or ''
   process=subprocess.Popen([executable,'-NoProfile','-NonInteractive','-STA','-WindowStyle','Hidden','-EncodedCommand',command],stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=environment,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0));PROCESS=process;STATE.update(status='open',pid=process.pid)
  try:out,err=process.communicate(timeout=120)
  except subprocess.TimeoutExpired:
   process.kill();process.communicate()
   with LOCK:
    if STATE['id']==id:STATE.update(status='timeout',error='文件夹窗口已超时关闭，请重新点击打开。')
   return
  with LOCK:
   if STATE['id']!=id or STATE['cancel']:return
   if process.returncode:STATE.update(status='error',error='Windows 文件夹选择器未能打开；请重试。高级设置仍可输入路径。');return
   result=json.loads(out.decode('utf-8-sig').strip());STATE.update({k:result[k] for k in ['status','path'] if k in result})
 except Exception:
  with LOCK:
   if STATE and STATE['id']==id:STATE.update(status='error',error='无法启动本机文件夹选择器。请确认 Studio 正在交互式 Windows 桌面运行。')
 finally:
  with LOCK:
   if PROCESS is process:PROCESS=None

def status(id):
 with LOCK:
  if not STATE or STATE['id']!=id:raise ValueError('Folder picker session expired.')
  return public()
def cancel(id):
 with LOCK:
  if not STATE or STATE['id']!=id:raise ValueError('Folder picker session expired.')
  if STATE['status'] in ['starting','open']:
   STATE.update(cancel=True,status='cancelled')
   if PROCESS and PROCESS.poll() is None:PROCESS.kill()
  return public()

using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Markup;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Shapes;
using Path = System.IO.Path;
using Forms = System.Windows.Forms;

public class Region {
    public int x, y, w, h;
    public string kind, mask;
    public double score;
}
public class Settings {
    public double conf, scale;
    public int grow;
    public bool contour;
}
public class Result {
    public string error, source, stamp, preview, settingsPath;
    public string @out;
    public bool alternate;
    public int width, height, block, grow;
    public double conf;
    public List<Region> regions;
}
public class Item {
    public string FilePath;
    public Settings Options;
    public Result Data;
    public string Error;
    public bool Active;
    public string Name { get { return Path.GetFileName(FilePath); } }
    public string Detail { get {
        if(Error!=null) return FilePath+"\n"+Error;
        return Data!=null && Data.@out!=null ? FilePath+"\n成品  "+Data.@out : FilePath;
    } }
    public string State { get {
        if (Active) return "处理中";
        if (Error != null) return "失败";
        if (Data == null) return "排队";
        return Data.@out == null ? "待复核" : (Data.alternate?"已另存 · ":"已保存 · ") + Data.regions.Count;
    }}
    public string Color { get {
        if (Active) return "#2465D8";
        if (Error != null) return "#C63643";
        return Data == null ? "#71869A" : Data.@out == null ? "#A06100" : "#087456";
    }}
}

class Studio {
    readonly string home = AppDomain.CurrentDomain.BaseDirectory;
    string config;
    readonly JavaScriptSerializer json = new JavaScriptSerializer { MaxJsonLength = 64000000 };
    readonly List<Item> items = new List<Item>();
    readonly HashSet<string> known = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
    readonly Queue<Item> waiting = new Queue<Item>();
    readonly Window win;
    readonly ListBox list;
    readonly Grid picture;
    readonly Canvas canvas;
    readonly Slider conf, grow, scale;
    readonly ComboBox mode;
    readonly TextBlock info, notice;
    readonly object gate = new object();
    const string help = "优先保存到原图旁的「P站打码」，写入失败会自动另存。未检出不导出，投稿前请逐张复核。";
    Settings defaults = new Settings {conf=.2, grow=15, scale=1.2};
    Process worker;
    string lastError;
    bool busy, dirty;
    volatile bool closing;
    int previewId;
    Item selected;
    List<Region> edits = new List<Region>();
    Point? start;
    Rectangle draft;
    T Get<T>(string name) where T:class { return (T)win.FindName(name); }
    Button Btn(string name) { return Get<Button>(name); }
    TextBlock Txt(string name) { return Get<TextBlock>(name); }

    [STAThread]
    public static int Main(string[] args) {
        try {
            var app = new Application();
            var studio = new Studio();
            if (args.Length > 0 && args[0] == "--test") {
                try { studio.Test(args.Skip(1).ToArray()); }
                finally { studio.Shutdown(); }
                return 0;
            }
            studio.win.Loaded += async delegate {
                try {
                    var d = await studio.Send(new {defaults=true});
                    studio.defaults.conf=d.conf;
                    studio.defaults.grow=d.grow;
                    studio.LoadSettings(d.settingsPath);
                    if (args.Length>0) studio.Add(args);
                } catch (Exception ex) { studio.notice.Text=ex.Message; }
            };
            return app.Run(studio.win);
        } catch (Exception ex) {
            if (args.Length>0 && args[0]=="--test") Console.Error.WriteLine(ex);
            else MessageBox.Show(ex.Message, "P站批量打码");
            return 1;
        }
    }
    Studio() {
        using(var stream=Assembly.GetExecutingAssembly().GetManifestResourceStream("Window.xaml"))
            win=(Window)XamlReader.Load(stream);
        list=Get<ListBox>("Queue");
        picture=Get<Grid>("Picture");
        canvas=Get<Canvas>("Boxes");
        mode=Get<ComboBox>("Mode");
        conf=Get<Slider>("Conf"); grow=Get<Slider>("Grow"); scale=Get<Slider>("Scale");
        info=Txt("Info"); notice=Txt("Notice");
        notice.Text=help;
        info.Text="可随时继续拖入，添加文件夹时包含子目录。";
        foreach(var slider in new[]{conf,grow,scale}) slider.ValueChanged += delegate { Labels(); };
        Btn("Reset").Click += delegate { Apply(defaults); };
        Btn("Add").Click += delegate {
            var dlg=new Microsoft.Win32.OpenFileDialog { Filter="图片|*.png;*.jpg;*.jpeg;*.webp;*.bmp",Multiselect=true };
            if (dlg.ShowDialog(win)==true) Add(dlg.FileNames);
        };
        Btn("Folder").Click += delegate {
            using(var dlg=new Forms.FolderBrowserDialog { ShowNewFolderButton=false, Description="选择图片文件夹（包含子目录）" })
                if(dlg.ShowDialog()==Forms.DialogResult.OK) Add(new[]{dlg.SelectedPath});
        };
        win.DragOver += (s,e) => {
            e.Effects=e.Data.GetDataPresent(DataFormats.FileDrop) ? DragDropEffects.Copy : DragDropEffects.None;
            e.Handled=true;
        };
        win.Drop += (s,e) => {
            var paths=e.Data.GetData(DataFormats.FileDrop) as string[];
            if(paths!=null) Add(paths);
        };
        Btn("Clear").Click += delegate {
            if(!CanDiscard()) return;
            dirty=false; known.Clear(); items.Clear(); list.Items.Clear();
            Select(null); Refresh(); notice.Text=help;
        };
        Btn("Stop").Click += delegate {
            while(waiting.Count>0) {
                var it=waiting.Dequeue();
                items.Remove(it); known.Remove(it.FilePath); list.Items.Remove(it);
            }
            Refresh();
        };
        Btn("Open").Click += delegate {
            var target=Destination();
            var dest=target==null?null:target.@out;
            if(dest!=null && File.Exists(dest))
                Process.Start("explorer.exe", "/select,\""+dest+"\"");
            else notice.Text="成品已被移动或删除。";
        };
        list.SelectionChanged += delegate {
            var next=list.SelectedItem as Item;
            if (next==selected) return;
            if (!CanDiscard()) { list.SelectedItem=selected; return; }
            Select(next);
        };
        Btn("Undo").Click += delegate { Select(selected); };
        Btn("Save").Click += delegate {
            if(edits.Count==0 && MessageBox.Show(win,"将这张误判成品改为 .bak 备份，保留原图？","撤回成品",MessageBoxButton.YesNo)!=MessageBoxResult.Yes) return;
            Submit(false);
        };
        Btn("Again").Click += delegate { if(CanDiscard()) Submit(true); };
        Get<Border>("Stage").SizeChanged += delegate { Fit(); };
        canvas.MouseLeftButtonDown += (s,e) => {
            if(!Editable()) return;
            start=e.GetPosition(canvas);
            draft=Outline(new Rect(start.Value,start.Value),Brushes.Gold);
            canvas.CaptureMouse();
        };
        canvas.MouseMove += (s,e) => {
            if(start.HasValue) Position(draft,new Rect(start.Value,Clamp(e.GetPosition(canvas))));
        };
        canvas.MouseLeftButtonUp += (s,e) => {
            if(!start.HasValue) return;
            var r=new Rect(start.Value,Clamp(e.GetPosition(canvas)));
            start=null; canvas.ReleaseMouseCapture(); canvas.Children.Remove(draft);
            if(r.Width<3 || r.Height<3) return;
            var data=selected.Data;
            double sx=data.width/picture.Width, sy=data.height/picture.Height;
            int x=(int)(r.Left*sx), y=(int)(r.Top*sy);
            edits.Add(new Region {x=x,y=y,w=Math.Min(data.width,(int)Math.Ceiling(r.Right*sx))-x,
                h=Math.Min(data.height,(int)Math.Ceiling(r.Bottom*sy))-y,kind="补"});
            Changed();
        };
        canvas.MouseRightButtonDown += (s,e) => {
            if(!Editable()) return;
            var point=e.GetPosition(canvas);
            var hit=edits.LastOrDefault(box=>Bounds(box).Contains(point));
            if(hit!=null) { edits.Remove(hit); Changed(); }
        };
        win.Closing += (s,e) => {
            if((busy || dirty) && MessageBox.Show(win,"仍有未完成的处理或修正，确定退出？","P站批量打码",MessageBoxButton.YesNo)!=MessageBoxResult.Yes) {
                e.Cancel=true; return;
            }
            try {
                if(config!=null) File.WriteAllText(config,json.Serialize(Current()));
            } catch(IOException) {} catch(UnauthorizedAccessException) {}
            Shutdown();
        };
        Labels(); Refresh();
    }
    void Shutdown() {
        closing=true;
        var p=worker;
        if(p!=null) {
            try { p.StandardInput.Close(); } catch(Exception) {}
            try {
                if(!p.WaitForExit(1500)) p.Kill();
            } catch(InvalidOperationException) {}
              catch(System.ComponentModel.Win32Exception) {}
        }
    }
    string ReadReply(int timeoutMs) {
        var p=worker;
        var response=p.StandardOutput.ReadLineAsync();
        if(!response.Wait(timeoutMs)) {
            try {
                if(!p.HasExited) p.Kill();
                p.WaitForExit(2000);
            } finally {
                worker=null;
                p.Dispose();
            }
            throw new TimeoutException("后台处理超时，已跳过。请检查成品目录后再重新检测这一张。");
        }
        if(response.Result==null) throw new Exception(lastError??"检测进程已退出，请检查模型和运行环境");
        return response.Result;
    }
    void Labels() {
        Txt("ConfValue").Text=(conf.Value/100).ToString("0.00");
        Txt("GrowValue").Text=grow.Value+" px";
        Txt("ScaleValue").Text=(scale.Value/10).ToString("0.0")+"%";
    }
    Settings Current() {
        return new Settings {conf=conf.Value/100, grow=(int)grow.Value, scale=scale.Value/10, contour=mode.SelectedIndex==1};
    }
    void Apply(Settings d) {
        conf.Value=d.conf*100; grow.Value=d.grow; scale.Value=d.scale*10; mode.SelectedIndex=d.contour?1:0;
    }
    void LoadSettings(string path) {
        config=path;
        Apply(defaults);
        string previous=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "PixivMosaic", "settings.json");
        var source=File.Exists(config)?config:previous;
        if(File.Exists(source)) {
            try { Apply(json.Deserialize<Settings>(File.ReadAllText(source))); }
            catch(Exception) { notice.Text="无法读取个人设置，已恢复默认值。"; Apply(defaults); }
        }
    }
    Result Request(object message) {
        lock(gate) {
            if(closing) throw new OperationCanceledException();
            if(worker==null || worker.HasExited) {
                string comfy=Environment.GetEnvironmentVariable("PIXIV_COMFY_HOME");
                if(String.IsNullOrEmpty(comfy)) comfy=@"D:\Users\69493\Desktop\ComfyUI-aki-v1.4";
                string python=Path.Combine(comfy,@"python\python.exe");
                if(!File.Exists(python)) throw new FileNotFoundException("找不到 ComfyUI 的 Python，请检查 "+python);
                var psi=new ProcessStartInfo(python,"-B -u \"mosaic.py\"") {
                    WorkingDirectory=home, UseShellExecute=false, CreateNoWindow=true,
                    RedirectStandardInput=true,RedirectStandardOutput=true,RedirectStandardError=true,
                    StandardOutputEncoding=Encoding.UTF8, StandardErrorEncoding=Encoding.UTF8
                };
                psi.EnvironmentVariables["PYTHONIOENCODING"]="utf-8";
                psi.EnvironmentVariables.Remove("PYTHONPATH");
                psi.EnvironmentVariables.Remove("PYTHONHOME");
                lastError=null;
                worker=new Process { StartInfo=psi };
                worker.ErrorDataReceived += (s,e)=>{ if(!String.IsNullOrWhiteSpace(e.Data)) lastError=e.Data; };
                worker.Start(); worker.BeginErrorReadLine();
            }
            var line=Encoding.UTF8.GetBytes(json.Serialize(message)+"\n");
            worker.StandardInput.BaseStream.Write(line,0,line.Length);
            worker.StandardInput.BaseStream.Flush();
            var reply=ReadReply(90000);
            var data=json.Deserialize<Result>(reply);
            if(!String.IsNullOrEmpty(data.error)) throw new Exception(data.error);
            return data;
        }
    }
    Task<Result> Send(object msg) { return Task.Run(()=>Request(msg)); }
    static IEnumerable<string> Files(string path) {
        if(File.Exists(path)) {
            string ext=Path.GetExtension(path).ToLowerInvariant();
            if(new[]{".png",".jpg",".jpeg",".webp",".bmp"}.Contains(ext)) yield return Path.GetFullPath(path);
            yield break;
        }
        if(!Directory.Exists(path) || Path.GetFileName(path.TrimEnd('\\'))=="P站打码" ||
           (File.GetAttributes(path) & FileAttributes.ReparsePoint)!=0) yield break;
        foreach(var child in Directory.GetFileSystemEntries(path).OrderBy(p=>p,StringComparer.OrdinalIgnoreCase))
            foreach(var f in Files(child)) yield return f;
    }
    void Add(string[] paths) {
        int count=0;
        notice.Text=help;
        foreach(string path in paths) {
            try {
                foreach(string f in Files(path)) {
                    if(!known.Add(f)) continue;
                    var it=new Item {FilePath=f,Options=Current()};
                    items.Add(it); list.Items.Add(it); waiting.Enqueue(it); count++;
                }
            } catch(Exception ex) { notice.Text="读取路径失败  "+ex.Message; }
        }
        if(count==0 && notice.Text==help) notice.Text="没有新增图片。重复项会跳过，可选中后重新检测或清空队列。";
        Refresh();
        if(!busy) Drain();
    }
    object Payload(Item it, List<Region> regions) {
        var old=it.Data;
        var opt=it.Options;
        return new {path=it.FilePath, contour=opt.contour, conf=opt.conf, grow=opt.grow, scale=opt.scale,
            source=old==null?null:old.source, @out=old==null?null:old.@out, stamp=old==null?null:old.stamp, regions=regions,
            withdraw=regions!=null && regions.Count==0 && old!=null && old.@out!=null};
    }
    async void Drain() {
        busy=true;
        while(waiting.Count>0 && !closing) {
            var it=waiting.Dequeue();
            it.Active=true;
            Refresh();
            try { it.Data=await Send(Payload(it,null)); }
            catch(Exception ex) { it.Error=ex.Message; }
            it.Active=false;
            if(it==selected) Select(it);
            if(list.SelectedIndex<0) list.SelectedItem=it;
        }
        busy=false; Refresh();
    }
    async void Submit(bool detect) {
        var it=selected;
        if(it==null || busy) return;
        busy=true; list.IsEnabled=false;
        var old=it.Options;
        it.Options=Current(); it.Active=true;
        Refresh();
        try {
            it.Data=await Send(Payload(it,detect?null:edits));
            it.Error=null; it.Active=false; dirty=false;
            Select(it);
            notice.Text="已更新所选图片。"+help;
        } catch(Exception ex) {
            it.Options=old; it.Active=false; notice.Text=ex.Message;
        }
        list.IsEnabled=true; Drain();
    }
    Result Destination() {
        var it=selected!=null && selected.Data!=null && selected.Data.@out!=null ?
            selected : items.LastOrDefault(a=>a.Data!=null && a.Data.@out!=null);
        return it==null?null:it.Data;
    }
    bool CanDiscard() {
        return !dirty || MessageBox.Show(win,"放弃这张图未保存的修正？","P站批量打码",MessageBoxButton.YesNo)==MessageBoxResult.Yes;
    }
    bool Editable() { return selected!=null && selected.Data!=null && !selected.Active; }
    void Buttons() {
        bool withdraw=Editable() && edits.Count==0 && selected.Data.@out!=null;
        Btn("Save").Content=withdraw?"撤回成品":"保存修正";
        Btn("Save").IsEnabled=Editable() && (edits.Count>0 || withdraw) && !busy;
        Btn("Undo").IsEnabled=dirty && !busy;
        Btn("Again").IsEnabled=selected!=null && !busy;
        var target=Destination();
        var dest=target==null?null:target.@out;
        Btn("Open").IsEnabled=dest!=null;
        Btn("Open").ToolTip=dest;
        var location=Txt("Location");
        location.Visibility=dest==null ? Visibility.Collapsed : Visibility.Visible;
        if(dest!=null) {
            location.Text=(target.alternate?"已改存至  ":"成品目录  ")+Path.GetDirectoryName(dest);
            location.ToolTip=dest;
        }
    }
    void Refresh() {
        int saved=items.Count(i=>i.Data!=null && i.Data.@out!=null);
        int review=items.Count(i=>i.Data!=null && i.Data.@out==null);
        int failed=items.Count(i=>i.Error!=null);
        int done=saved+review+failed;
        Txt("Count").Text="队列  "+done+" / "+items.Count;
        Txt("Summary").Text=String.Format("已保存 {0}      待复核 {1}      失败 {2}",saved,review,failed);
        Get<ProgressBar>("Progress").Value=items.Count==0?0:100.0*done/items.Count;
        Btn("Clear").IsEnabled=!busy && items.Count>0;
        Btn("Stop").IsEnabled=waiting.Count>0;
        Txt("Hint").Text=busy?"正在处理图片…":"拖入图片或文件夹";
        list.Items.Refresh(); Buttons();
    }

    async void Select(Item it) {
        int token=++previewId;
        selected=it; dirty=false; start=null;
        picture.Visibility=Visibility.Collapsed;
        Get<StackPanel>("Empty").Visibility=Visibility.Visible;
        Get<Image>("Photo").Source=null;
        edits.Clear(); Buttons();
        if(it==null) { info.Text="可随时继续拖入，添加文件夹时包含子目录。"; return; }
        if(it.Data==null) { info.Text=it.Error??it.State; return; }
        var data=it.Data;
        edits=new List<Region>(data.regions);
        info.Text="正在读取预览…";
        try {
            byte[] bytes;
            if(data.@out==null) {
                var reply=await Send(new {path=it.FilePath,source=data.source,preview=true});
                if(token!=previewId) return;
                bytes=Convert.FromBase64String(reply.preview);
            } else {
                bytes=await Task.Run(()=>File.ReadAllBytes(data.@out));
                if(token!=previewId) return;
            }
            ShowPhoto(bytes);
            info.Text=data.@out==null ? "未检出 · 当前为原图，尚未导出。可拖框补码后保存。" :
                String.Format("{0} × {1}    {2}    颗粒 ≥ {3} px    外扩 {4} px    {5}",
                    data.width,data.height,it.Options.contour?"贴合轮廓":"快速框选",data.block,it.Options.grow,
                    String.Join("   ",edits.GroupBy(b=>b.kind).Select(g=>g.Key+" "+g.Count())));
            Buttons();
        } catch(Exception ex) { if(token==previewId) info.Text=ex.Message; }
    }
    void ShowPhoto(byte[] bytes) {
        var bitmap=new BitmapImage();
        using(var ms=new MemoryStream(bytes)) {
            bitmap.BeginInit(); bitmap.CacheOption=BitmapCacheOption.OnLoad;
            bitmap.StreamSource=ms;
            bitmap.DecodePixelWidth=Math.Max(1,(int)(selected.Data.width*Math.Min(1.0,2000.0/Math.Max(selected.Data.width,selected.Data.height))));
            bitmap.EndInit(); bitmap.Freeze();
        }
        Get<Image>("Photo").Source=bitmap;
        Get<StackPanel>("Empty").Visibility=Visibility.Collapsed;
        picture.Visibility=Visibility.Visible;
        Fit();
    }
    void Fit() {
        if(selected==null || selected.Data==null || picture.Visibility!=Visibility.Visible) return;
        var stage=Get<Border>("Stage");
        var d=selected.Data;
        double ratio=Math.Min(stage.ActualWidth/d.width,stage.ActualHeight/d.height);
        picture.Width=d.width*ratio; picture.Height=d.height*ratio;
        Draw();
    }
    Point Clamp(Point p) {
        return new Point(Math.Max(0,Math.Min(p.X,picture.Width)),Math.Max(0,Math.Min(p.Y,picture.Height)));
    }
    Rect Bounds(Region b) {
        double sx=picture.Width/selected.Data.width, sy=picture.Height/selected.Data.height;
        return new Rect(b.x*sx,b.y*sy,b.w*sx,b.h*sy);
    }
    void Position(Rectangle shape,Rect r) {
        Canvas.SetLeft(shape,r.X); Canvas.SetTop(shape,r.Y);
        shape.Width=r.Width; shape.Height=r.Height;
    }
    Rectangle Outline(Rect r, Brush brush) {
        var shape=new Rectangle {Stroke=brush,StrokeThickness=1.5,StrokeDashArray=new DoubleCollection{4,2}};
        Position(shape,r); canvas.Children.Add(shape); return shape;
    }
    void Draw() {
        canvas.Children.Clear();
        foreach(var b in edits) {
            var rect=Bounds(b);
            var shape=Outline(rect,b.kind=="补"?Brushes.Gold:Brushes.Turquoise);
            shape.ToolTip=b.kind=="补"?"手动补框":b.kind+"  "+b.score.ToString("P0");
            shape.Fill=Brushes.Transparent;
        }
    }
    void Changed() {
        dirty=true; Draw(); Buttons();
        info.Text="待保存 · "+edits.Count+" 个区域。底图仍为上次结果，保存修正后更新。";
    }
    // Headless integration check on a synthetic fixture.
    void Test(string[] paths) {
        System.Threading.SynchronizationContext.SetSynchronizationContext(
            new System.Windows.Threading.DispatcherSynchronizationContext(win.Dispatcher));
        if(paths.Length!=1 || !Path.GetFileName(paths[0]).StartsWith("fixture-"))
            throw new ArgumentException("Expected a synthetic fixture-*.png in a fresh folder");
        var init=Request(new {defaults=true});
        if(init.conf<=0) throw new Exception("workflow");
        if(String.IsNullOrEmpty(init.settingsPath) || !Directory.Exists(Path.GetDirectoryName(init.settingsPath)))
            throw new Exception("settings directory");
        LoadSettings(init.settingsPath);
        // The idle worker will not send an unsolicited second reply. Ensure
        // the timeout releases it and the next real request starts a new one.
        try { ReadReply(150); throw new Exception("expected worker timeout"); }
        catch(TimeoutException) { if(worker!=null) throw new Exception("worker reset"); }
        var it=new Item {FilePath=paths[0],Options=Current()};
        foreach(bool contour in new[]{false,true}) {
            it.Options.contour=contour;
            it.Data=Request(Payload(it,null));
            if(it.Data.@out!=null || it.Data.regions.Count!=0) throw new Exception("false positive");
        }
        var preview=Request(new {path=paths[0],preview=true,source=it.Data.source});
        selected=it; ShowPhoto(Convert.FromBase64String(preview.preview));
        var manual=new List<Region> {new Region {x=5,y=5,w=50,h=48,kind="补"}};
        it.Data=Request(Payload(it,manual));
        var dest=it.Data.@out;
        it.Options.scale=2;
        it.Data=Request(Payload(it,manual));
        if(dest!=it.Data.@out || !File.Exists(dest)) throw new Exception("output");
        edits=manual;
        ShowPhoto(File.ReadAllBytes(dest));
        items.Add(it); list.Items.Add(it); list.SelectedItem=it;
        var root=(Grid)win.Content;
        root.Measure(new Size(1080,702)); root.Arrange(new Rect(0,0,1080,702));
        root.UpdateLayout(); Fit(); Refresh(); root.UpdateLayout();
        if(!Btn("Save").IsEnabled || !Btn("Open").IsEnabled || Destination().@out!=dest ||
           !Txt("Location").Text.Contains(Path.GetDirectoryName(dest))) throw new Exception("output controls");
        var snap=new RenderTargetBitmap(1080,742,96,96,PixelFormats.Pbgra32);
        snap.Render(root);
        var png=new PngBitmapEncoder();
        png.Frames.Add(BitmapFrame.Create(snap));
        using(var f=File.Open(Path.Combine(Path.GetDirectoryName(dest),"layout.png"),FileMode.CreateNew))
            png.Save(f);
        it.Data=Request(Payload(it,new List<Region>()));
        if(File.Exists(dest)) throw new Exception("withdraw");
        items.Clear(); list.Items.Clear(); known.Clear();
        string folder=Path.GetDirectoryName(paths[0]);
        string nested=Directory.CreateDirectory(Path.Combine(folder,"子目录")).FullName;
        File.Copy(paths[0],Path.Combine(nested,Path.GetFileName(paths[0])));
        using(var bad=File.Open(Path.Combine(folder,"0-bad.jpg"),FileMode.CreateNew)) bad.WriteByte(0);
        Add(new[]{paths[0],folder,paths[0]});
        var frame=new System.Windows.Threading.DispatcherFrame();
        var timer=new System.Windows.Threading.DispatcherTimer { Interval=TimeSpan.FromMilliseconds(50) };
        var elapsed=Stopwatch.StartNew();
        timer.Tick += delegate {
            if((!busy && Get<Image>("Photo").Source!=null) || elapsed.Elapsed.TotalSeconds>12) frame.Continue=false;
        };
        timer.Start(); System.Windows.Threading.Dispatcher.PushFrame(frame); timer.Stop();
        if(items.Count!=3 || items[0].State!="待复核" || items[1].State!="失败" ||
            items[2].State!="待复核" || selected!=items[0] || Get<Image>("Photo").Source==null)
            throw new Exception("queue");
    }
}

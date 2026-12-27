import Cocoa
@preconcurrency import WebKit

// One offline view, with the compiled Eshkol child as the only numerical engine.
let testing = CommandLine.arguments.contains("--self-test")

func trace(_ text: String) {
    if testing { FileHandle.standardError.write(Data((text+"\n").utf8)) }
}

enum TrialError: Error { case malformed, engineFailed }

func compute(_ input: String) throws -> String {
    let comparing = input.hasPrefix("compare\n")
    let request = comparing ? String(input.dropFirst(8)) : input
    let values = request.split(separator:"\n", omittingEmptySubsequences:false)
    guard request.utf8.count <= 6000, values.last == "", values.count >= 4,
          let count = Int(values[0]), count <= 60, count >= 2 else {throw TrialError.malformed}
    if comparing {
        guard values.count == count*4+4,
              values.dropLast().allSatisfy({ $0.count <= 16 && Int64($0) != nil })
            else {throw TrialError.malformed}
    } else {
        guard count >= 5, values.count == count*2+4,
              let index = Int(values[1]), (1..<(count-1)).contains(index),
              values.dropLast().allSatisfy({ field in
                field.count <= 20 && field.allSatisfy({ "0123456789.-".contains($0) })
                    && Double(field)?.isFinite == true
              }) else {throw TrialError.malformed}
    }
    let process = Process(), stdin = Pipe(), stdout = Pipe()
    process.executableURL = Bundle.main.executableURL!.deletingLastPathComponent()
        .appendingPathComponent(comparing ? "fieldbook-compare" : "fieldbook-engine")
    process.standardInput = stdin
    process.standardOutput = stdout
    process.standardError = FileHandle.nullDevice
    try process.run()
    try stdin.fileHandleForWriting.write(contentsOf: Data(request.utf8))
    try stdin.fileHandleForWriting.close()
    let data = stdout.fileHandleForReading.readDataToEndOfFile()
    process.waitUntilExit()
    guard process.terminationReason == .exit, [0,1].contains(process.terminationStatus),
          let response = try JSONSerialization.jsonObject(with: data) as? [String:Any],
          response["schema"] as? String == (comparing ? "fieldbook.compare/1" : "fieldbook/1"),
          let status = response["status"] as? String,
          (process.terminationStatus == 1 ? status == "review" : ["measured","pass"].contains(status)),
          let result = String(data:data, encoding:.utf8) else { throw TrialError.engineFailed }
    return result
}

final class Controller: NSObject, NSApplicationDelegate, WKNavigationDelegate, WKScriptMessageHandlerWithReply, WKUIDelegate {
    private var window: NSWindow!
    private var view: WKWebView!
    private let entry = Bundle.main.url(forResource:"index", withExtension:"html")!
    private let worker = DispatchQueue(label:"fieldbook.native")
    func applicationDidFinishLaunching(_ notification: Notification) {
        trace("Starting offline WKWebView")
        let cfg = WKWebViewConfiguration()
        cfg.websiteDataStore = .nonPersistent()
        for handler in ["measure","save"] {
            cfg.userContentController.addScriptMessageHandler(self, contentWorld:.page, name:handler)
        }
        view = WKWebView(frame:NSRect(x:0,y:0,width:1160,height:800), configuration:cfg)
        view.navigationDelegate=self
        view.uiDelegate=self
        window = NSWindow(contentRect:view.frame, styleMask:[.titled,.resizable,.closable,.miniaturizable],
                          backing:.buffered, defer:false)
        window.title = "Eshkol Fieldbook"
        window.isReleasedWhenClosed = false
        window.minSize = NSSize(width:480,height:560)
        window.contentView = view
        window.center()
        if !testing {
            let bar = NSMenu()
            let app = bar.addItem(withTitle:"Fieldbook", action:nil, keyEquivalent:"")
            app.submenu = NSMenu(title:"Fieldbook")
            app.submenu?.addItem(withTitle:"Quit Fieldbook",action:#selector(NSApplication.terminate(_:)),keyEquivalent:"q")
            let edit = bar.addItem(withTitle:"Edit",action:nil,keyEquivalent:"")
            edit.submenu = NSMenu(title:"Edit")
            for (title,key,selector) in [("Undo","z","undo:"),("Cut","x","cut:"),("Copy","c","copy:"),("Paste","v","paste:"),("Select All","a","selectAll:")] {
                edit.submenu?.addItem(withTitle:title,action:Selector(selector),keyEquivalent:key)
            }
            NSApp.mainMenu = bar
            window.makeKeyAndOrderFront(nil)
            NSApp.activate(ignoringOtherApps:true)
        }
        trace("Loading application page")
        view.loadFileURL(entry, allowingReadAccessTo:entry)
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender:NSApplication)->Bool { true }

    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        guard let url=action.request.url else { decisionHandler(.cancel); return }
        trace("navigation " + url.lastPathComponent)
        if url.isFileURL && url.standardizedFileURL == entry.standardizedFileURL {
            decisionHandler(.allow); return
        }
        if !testing && action.navigationType == .linkActivated && url.scheme=="https" && url.host=="www.itl.nist.gov" {
            NSWorkspace.shared.open(url)
        }
        decisionHandler(.cancel)
    }

    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage, replyHandler: @escaping (Any?,String?) -> Void) {
        guard message.frameInfo.isMainFrame, message.webView === view,
              message.frameInfo.request.url?.standardizedFileURL == entry.standardizedFileURL else {
            replyHandler(nil,"Unexpected document");return
        }
        trace("bridge " + message.name)
        if message.name=="measure", let input=message.body as? String {
            worker.async {
                let output = try? compute(input)
                DispatchQueue.main.async {
                    replyHandler(output,output == nil ? "Cannot evaluate this table" : nil)
                }
            }
            return
        }
        guard !testing, message.name=="save", let body=message.body as? [String:String],
              let name=body["name"], ["experiment.esk","result.json","baseline.fieldbook.json","comparison.json","comparison.esk","project.fieldbook.json","project-result.json"].contains(name),
              let text=body["content"], text.utf8.count<=64000 else {
            replyHandler(nil,"Unexpected request");return
        }
        let panel=NSSavePanel()
        panel.nameFieldStringValue=name
        panel.beginSheetModal(for:window){answer in
            guard answer == .OK, let dest=panel.url else { replyHandler(false,nil);return }
            do { try text.write(to:dest,atomically:true,encoding:.utf8);replyHandler(true,nil) }
            catch { replyHandler(nil,"Cannot save the selected file.") }
        }
    }

    func webView(_ webView:WKWebView,runOpenPanelWith parameters:WKOpenPanelParameters,
                 initiatedByFrame frame:WKFrameInfo,completionHandler:@escaping ([URL]?)->Void) {
        guard !testing,frame.isMainFrame else { completionHandler(nil);return }
        let panel=NSOpenPanel()
        panel.allowsMultipleSelection=false
        panel.canChooseDirectories=false
        panel.beginSheetModal(for:window){ answer in completionHandler(answer == .OK ? panel.urls:nil) }
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        trace("Cannot open application page: " + error.localizedDescription)
        if testing {exit(1)}
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        guard testing else {return}
        trace("Document ready")
        let actions = """
        const q=id=>document.getElementById(id);
        async function waitFor(check){
          for(let n=0;n<160;n++){
            if(q('status').className==='err')throw new Error(q('status').textContent);
            if(q('cmpStatus').dataset.verdict==='invalid')throw new Error(q('cmpMessage').textContent);
            if(q('projectStatus').dataset.grade==='invalid')throw new Error(q('projectError').textContent);
            if(check())return;
            await new Promise(r=>setTimeout(r,75))
          }
          throw new Error('Timeout: '+q('status').textContent)
        }
        await waitFor(()=>!q('take').disabled);
        q('hint').click(); q('take').click();
        if(!q('headline').textContent.includes('96.2%')) throw new Error('Pontius mismatch');
        q('limit').value='0.0001';q('limit').dispatchEvent(new Event('input'));
        q('json').click(); await waitFor(()=>q('exportBox').open);
        const result=JSON.parse(q('saved').value);
        if(result.status!=='review'||result.holdout!==17)throw new Error('review mismatch');
        q('dismiss').click();q('input').click();q('example').click();q('apply').click();
        await waitFor(()=>!q('take').disabled);
        q('hint').click();q('take').click();
        if(!q('headline').textContent.includes('22.2%'))throw new Error('custom table mismatch');
        q('save').click();
        if(!q('saved').value.includes('(define chosen 2)'))throw new Error('source mismatch');
        q('dismiss').click();q('reset').click();
        await waitFor(()=>!q('take').disabled);
        if(!q('dataset').textContent.includes('NIST')||!q('check').hidden)throw new Error('reset mismatch');
        q('compareMode').click();
        await waitFor(()=>q('cmpStatus').dataset.verdict==='review');
        if(q('cmpCount').textContent!=='3 of 11')throw new Error('comparison mismatch');
        q('cmpSave').click();
        if(JSON.parse(q('saved').value).schema!=='fieldbook.baseline/1')throw new Error('baseline mismatch');
        q('dismiss').click();
        q('cmpAtol').value='0.11'; q('cmpAtol').dispatchEvent(new Event('input'));
        q('cmpRun').click();
        await waitFor(()=>q('cmpStatus').dataset.verdict==='pass');
        q('measureMode').click();
        if(!q('dataset').textContent.includes('NIST'))throw new Error('mode switch failed');
        q('projectMode').click();q('projectExample').click();
        await waitFor(()=>q('projectStatus').dataset.grade==='review');
        q('projectSave').click();
        const project=JSON.parse(q('saved').value);
        if(project.schema!=='fieldbook.project/1'||project.calibration.index!==9)throw new Error('project export mismatch');
        q('dismiss').click();q('editComparison').click();
        q('cmpAtol').value='0.11';q('cmpAtol').dispatchEvent(new Event('input'));q('cmpRun').click();
        await waitFor(()=>q('cmpStatus').dataset.verdict==='pass');
        q('projectMode').click();q('projectRun').click();
        await waitFor(()=>q('projectStatus').dataset.grade==='pass');
        q('projectReport').click();
        if(JSON.parse(q('saved').value).status!=='pass')throw new Error('combined report mismatch');
        return 'PASS WKWebView + native Eshkol: NIST, review, custom, export source, reset, compare, baseline, tolerance, return, project, rerun'
        """
        view.callAsyncJavaScript(actions,arguments:[:],in:nil,in:.page) { result in
            switch result {
            case .success(let output): trace(String(describing: output));exit(0)
            case .failure(let err): trace("FAIL: " + (err as NSError).description);exit(1)
            }
        }
    }
}
let app = NSApplication.shared
let delegate = Controller()
app.setActivationPolicy(testing ? .accessory : .regular)
app.delegate = delegate
app.run()

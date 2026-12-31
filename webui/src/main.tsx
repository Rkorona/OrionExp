import { StrictMode, useEffect, useState, type FormEvent } from "react";
import { createRoot } from "react-dom/client";
import * as ctl from "./orionctl";
import { ModuleStore } from "./ModuleStore";
import "./style.css";

const size = (bytes: number) => `${(bytes / 1024 / 1024).toFixed(1)} MB`;
const message = (e: unknown) => (e instanceof Error ? e.message : String(e));

function App() {
  const [status, setStatus] = useState<ctl.Status>();
  const [query, setQuery] = useState("");
  const [result, setResult] = useState<{ total: number; items: ctl.App[] }>();
  const [installed, setInstalled] = useState<ctl.RootModule[]>();
  const [busy, setBusy] = useState("");
  const [notice, setNotice] = useState("");
  const [report, setReport] = useState("");

  // One command at a time; every failure is shown.
  async function run(label: string, task: () => Promise<void>) {
    setBusy(label);
    setNotice("");
    try {
      await task();
    } catch (e) {
      setNotice(message(e));
    } finally {
      setBusy("");
    }
  }

  useEffect(() => {
    if (ctl.available) run("读取状态", async () => setStatus(await ctl.status()));
  }, []);

  if (!ctl.available) {
    return (
      <main>
        <h1>Orion Expansion</h1>
        <p>请在 KernelSU 管理器中打开本页面。当前环境没有 KernelSU 接口。</p>
      </main>
    );
  }

  const sync = () =>
    run("同步中", async () => {
      await ctl.sync();
      setStatus(await ctl.status());
      setResult(undefined);
    });

  const search = (event: FormEvent) => {
    event.preventDefault();
    run("搜索中", async () => setResult(await ctl.search(query)));
  };

  const download = (app: ctl.App, asset: ctl.Asset) =>
    run(`下载 ${asset.name}`, async () => {
      const done = await ctl.download(app.id, asset.id);
      const check = done.sha256Verified ? "SHA-256 校验通过" : "目录未提供哈希，仅核对了大小";
      setNotice(`已保存到 ${done.path}（${check}）`);
    });

  const loadModules = () =>
    run("读取已安装模块", async () => {
      const res = await ctl.modules();
      setInstalled(res.modules);
    });

  const moduleAction = (mod: ctl.RootModule, action: ctl.ModuleAction) => {
    const labelMap: Record<ctl.ModuleAction, string> = {
      disable: `停用模块 ${mod.name || mod.id}？重启后生效，可随时回滚。`,
      enable: `启用模块 ${mod.name || mod.id}？重启后生效。`,
      remove: `标记卸载模块 ${mod.name || mod.id}？重启后生效，重启前可点“回滚”取消。`,
      rollback: `回滚模块 ${mod.name || mod.id} 的待卸载/停用标记？重启后恢复启用。`,
    };
    if (!confirm(labelMap[action])) return;
    run(`操作 ${mod.id}`, async () => {
      await ctl.setModuleState(mod.id, action);
      setInstalled((await ctl.modules()).modules);
      setNotice(`已更新 ${mod.id} 标记（${action}），重启后生效`);
    });
  };

  return (
    <main>
      <h1>Orion Expansion</h1>
      <section>
        <p>
          {status?.catalog
            ? `本地索引：${status.catalog.appCount} 个应用，生成于 ${new Date(status.catalog.generatedAt).toLocaleString()}`
            : "尚无本地索引"}
        </p>
        <button disabled={!!busy} onClick={sync}>同步索引</button>
      </section>

      <form onSubmit={search}>
        <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="搜索名称、仓库或简介" />
        <button disabled={!!busy || !status?.catalog}>搜索</button>
      </form>

      <p className="notice" role="status">{busy ? `${busy}…` : notice}</p>

      {result && <p>共 {result.total} 个结果，显示 {result.items.length} 个</p>}
      {result?.items.map((app) => (
        <article key={app.id}>
          <h2>{app.name} <small>{app.version}</small></h2>
          <small>{app.repository} · ★ {app.stars ?? "?"}</small>
          {app.riskFlags?.includes("debug_build") && <p className="warn">调试版构建，更新时可能需要重装</p>}
          <p>{app.description}</p>
          {app.assets.map((asset) => (
            <button key={asset.id} className="asset" disabled={!!busy} onClick={() => download(app, asset)}>
              {asset.name}
              <small>{size(asset.size)} · {asset.abis.join(", ") || "架构未标明"} · {asset.sha256 ? "有哈希" : "无哈希"}</small>
            </button>
          ))}
        </article>
      ))}

      <ModuleStore busy={!!busy} run={run} />

      <section>
        <button disabled={!!busy} onClick={loadModules}>已安装模块</button>
        <button disabled={!!busy} onClick={() => run("诊断中", async () => setReport(JSON.stringify(await ctl.diagnostics(), null, 2)))}>诊断</button>
        <button disabled={!!busy} onClick={() => run("读取日志", async () => setReport((await ctl.logs()).lines.join("\n") || "暂无日志"))}>日志</button>
        <button
          disabled={!!busy}
          onClick={() => {
            if (!confirm("删除本地索引和日志？已下载的文件会保留。")) return;
            run("清理中", async () => {
              await ctl.clean();
              setStatus(await ctl.status());
              setResult(undefined);
              setReport("");
            });
          }}
        >清理数据</button>
        {installed?.map((mod) => (
          <article key={mod.id}>
            <h2>{mod.name || mod.id} <small>{mod.version || ""}</small></h2>
            <small>
              {mod.id} · {mod.pendingRemove ? "待卸载" : mod.disabled ? "已停用" : "已启用"}
            </small>
            {mod.description && <p>{mod.description}</p>}
            <p>
              {!mod.disabled && !mod.pendingRemove && (
                <button disabled={!!busy} onClick={() => moduleAction(mod, "disable")}>停用</button>
              )}
              {mod.disabled && !mod.pendingRemove && (
                <button disabled={!!busy} onClick={() => moduleAction(mod, "enable")}>启用</button>
              )}
              {!mod.pendingRemove && (
                <button disabled={!!busy} onClick={() => moduleAction(mod, "remove")}>卸载</button>
              )}
              {(mod.disabled || mod.pendingRemove) && (
                <button disabled={!!busy} onClick={() => moduleAction(mod, "rollback")}>回滚</button>
              )}
            </p>
          </article>
        ))}
        {report && <pre>{report}</pre>}
      </section>
    </main>
  );
}

createRoot(document.getElementById("root")!).render(<StrictMode><App /></StrictMode>);

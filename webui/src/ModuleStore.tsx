import { useState, type FormEvent } from "react";
import * as ctl from "./orionctl";

type Run = (label: string, task: () => Promise<void>) => void;

// Two steps: download and inspect first, install only the reviewed hash.
export function ModuleStore({ busy, run }: { busy: boolean; run: Run }) {
  const [query, setQuery] = useState("");
  const [result, setResult] = useState<{ total: number; items: ctl.CatalogModule[] }>();
  const [review, setReview] = useState<ctl.ModuleReview>();
  const [output, setOutput] = useState("");

  const search = (event: FormEvent) => {
    event.preventDefault();
    run("搜索模块", async () => {
      setReview(undefined);
      setResult(await ctl.moduleSearch(query));
    });
  };

  const prepare = (id: string) =>
    run("下载并检查模块", async () => {
      setOutput("");
      setReview(undefined);
      setReview(await ctl.modulePrepare(id));
    });

  const install = (item: ctl.CatalogModule, reviewed: ctl.ModuleReview) => {
    if (!confirm(`以 Root 权限安装 ${item.name}（${item.repository}）？模块可以完全控制设备，目录不做安全审核。`)) return;
    run("安装模块", async () => {
      setOutput((await ctl.moduleInstall(item.id, reviewed.sha256)).output || "安装完成");
      setReview(undefined);
    });
  };

  return (
    <section>
      <h2>模块目录</h2>
      <button disabled={busy} onClick={() => run("同步模块目录", async () => {
        const done = await ctl.moduleSync();
        setOutput(`已同步 ${done.moduleCount} 个模块`);
        setResult(undefined);
      })}>同步模块目录</button>
      <form onSubmit={search}>
        <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="搜索模块" />
        <button disabled={busy}>搜索</button>
      </form>
      {output && <pre>{output}</pre>}
      {result && <p>共 {result.total} 个结果，显示 {result.items.length} 个</p>}
      {result?.items.map((item) => (
        <article key={item.id}>
          <h2>{item.name} <small>{item.version}</small></h2>
          <small>{item.repository} · ★ {item.stars} · {(item.asset.size / 1024 / 1024).toFixed(1)} MB</small>
          <p>{item.description}</p>
          {review?.id !== item.id ? (
            <button className="asset" disabled={busy} onClick={() => prepare(item.id)}>下载并检查</button>
          ) : (
            <>
              <ul>
                <li>脚本：{review.inspection.installScripts.join("、") || "无"}</li>
                <li>system 覆盖文件：{review.inspection.systemFileCount} 个</li>
                <li>SELinux 规则：{review.inspection.sepolicyChanges ? "有改动" : "无"}</li>
                <li>早期启动注入：{review.inspection.earlyBootInjection ? "有" : "无"}</li>
                <li>Zygisk：{review.inspection.usesZygisk ? "需要" : "不需要"}</li>
              </ul>
              {review.inspection.systemFiles.length > 0 && <pre>{review.inspection.systemFiles.join("\n")}</pre>}
              <small>SHA-256 {review.sha256}</small>
              <p>
                <button disabled={busy} onClick={() => install(item, review)}>确认安装</button>
                <button disabled={busy} onClick={() => setReview(undefined)}>取消</button>
              </p>
            </>
          )}
        </article>
      ))}
    </section>
  );
}

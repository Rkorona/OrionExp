import { exec } from "kernelsu";

const BIN = "/data/adb/modules/orion_expansion/bin/orionctl";
const ID = /^(app|asset):github:\d+$/;

export interface Asset {
  id: string;
  name: string;
  size: number;
  abis: string[];
  sha256: string | null;
}

export interface App {
  id: string;
  name: string;
  repository: string;
  description: string | null;
  stars: number | null;
  version: string;
  riskFlags: string[] | null;
  assets: Asset[];
}

export interface Status {
  catalog: { generatedAt: string; appCount: number } | null;
}

export interface Downloaded {
  path: string;
  sha256: string;
  sha256Verified: boolean;
}

/** False in an ordinary browser, where the KernelSU bridge is not injected. */
export const available = "ksu" in window;

// Every command is a fixed template. The only variable parts are validated ids and hex.
async function call<T>(args: string): Promise<T> {
  const { errno, stdout, stderr } = await exec(`${BIN} ${args}`);
  let value: unknown;
  try {
    value = JSON.parse(stdout);
  } catch {
    throw new Error(stderr.trim() || `orionctl 退出码 ${errno}`);
  }
  const error = (value as { error?: string }).error;
  if (error) throw new Error(error);
  return value as T;
}

const hex = (text: string) =>
  Array.from(new TextEncoder().encode(text), (b) => b.toString(16).padStart(2, "0")).join("");

export const status = () => call<Status>("status");
export const sync = () => call<unknown>("sync");
export const search = (query: string) =>
  call<{ total: number; items: App[] }>(`search --hex '${hex(query)}'`);
export const diagnostics = () => call<unknown>("diagnostics");
export const logs = () => call<{ lines: string[] }>("logs");
export const clean = () => call<unknown>("clean");

export function download(appId: string, assetId: string) {
  if (!ID.test(appId) || !ID.test(assetId)) return Promise.reject(new Error("无效的条目 ID"));
  return call<Downloaded>(`download ${appId} ${assetId}`);
}

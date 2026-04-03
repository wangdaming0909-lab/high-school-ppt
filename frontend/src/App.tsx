import { useState } from "react";

const SUBJECTS = [
  "语文",
  "数学",
  "英语",
  "物理",
  "化学",
  "生物",
  "思想政治",
  "历史",
  "地理",
  "信息技术",
  "通用技术",
  "音乐",
  "美术",
  "体育与健康",
];

const STAGES = ["高一（必修）", "高一（选择性必修衔接）", "高二", "高三（一轮复习）", "高三（二轮复习）", "高三（冲刺）"];

const FOUNDATIONS = ["基础薄弱", "中等", "较好", "培优拓展"];

type Provider = "openai" | "anthropic" | "deepseek" | "dashscope" | "custom_openai";

const PROVIDER_MODELS: Record<Provider, string[]> = {
  openai: ["gpt-4o-mini", "gpt-4o", "gpt-4-turbo"],
  anthropic: ["claude-3-5-sonnet-20241022", "claude-3-5-haiku-20241022", "claude-3-opus-20240229"],
  deepseek: ["deepseek-chat", "deepseek-reasoner"],
  dashscope: ["qwen-plus", "qwen-turbo", "qwen-max"],
  custom_openai: ["（在下方填写你的模型名）"],
};

export default function App() {
  const [subject, setSubject] = useState(SUBJECTS[0]);
  const [stage, setStage] = useState(STAGES[0]);
  const [foundation, setFoundation] = useState(FOUNDATIONS[1]);
  const [supplementary, setSupplementary] = useState("");
  const [provider, setProvider] = useState<Provider>("dashscope");
  const [model, setModel] = useState(PROVIDER_MODELS.dashscope[0]);
  const [customBaseUrl, setCustomBaseUrl] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const onProviderChange = (p: Provider) => {
    setProvider(p);
    const list = PROVIDER_MODELS[p];
    if (p === "custom_openai") setModel("");
    else setModel(list[0]);
  };

  const submit = async () => {
    setError(null);
    setLoading(true);
    try {
      const fd = new FormData();
      fd.append("subject", subject);
      fd.append("stage", stage);
      fd.append("foundation_type", foundation);
      fd.append("supplementary", supplementary);
      fd.append("provider", provider);
      fd.append("model", model.trim() || "qwen-plus");
      fd.append("custom_base_url", customBaseUrl.trim());
      if (file) fd.append("file", file);

      const res = await fetch("/api/generate", { method: "POST", body: fd });
      if (!res.ok) {
        const t = await res.text();
        throw new Error(t || `HTTP ${res.status}`);
      }
      const blob = await res.blob();
      const cd = res.headers.get("Content-Disposition");
      let filename = "课件.pptx";
      const m = cd?.match(/filename="([^"]+)"/);
      if (m) filename = decodeURIComponent(m[1]);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      a.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  };

  return (
    <>
      <h1>高中智能课件生成</h1>
      <p className="sub">上传教案后由大模型生成与正文强相关的 PPT；未上传时按「导—思—议—展—评」五环结构生成。</p>

      <div className="banner">
        幻灯片<strong>内容与结构</strong>由您选择的大模型 API 生成；本服务负责解析文档、调用模型与组装
        .pptx。默认使用通义千问（阿里云百炼 OpenAI 兼容），请在 <code style={{ color: "var(--accent)" }}>backend/.env</code>{" "}
        中配置 <code style={{ color: "var(--accent)" }}>DASHSCOPE_API_KEY</code>；选用其他厂商时再配置对应 Key。
      </div>

      <div className="card">
        <div className="grid2">
          <div>
            <label htmlFor="subject">科目</label>
            <select id="subject" value={subject} onChange={(e) => setSubject(e.target.value)}>
              {SUBJECTS.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="stage">阶段</label>
            <select id="stage" value={stage} onChange={(e) => setStage(e.target.value)}>
              {STAGES.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
          </div>
        </div>
        <div style={{ marginTop: "1rem" }}>
          <label htmlFor="foundation">基础类型</label>
          <select id="foundation" value={foundation} onChange={(e) => setFoundation(e.target.value)}>
            {FOUNDATIONS.map((f) => (
              <option key={f} value={f}>
                {f}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="card">
        <label htmlFor="file">教案文档（可选）</label>
        <div className="file-row">
          <input
            id="file"
            type="file"
            accept=".pdf,.docx,.html,.htm,.txt,.md"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          />
        </div>
        <p className="hint">支持 PDF、Word（.docx）、HTML、纯文本；老版 .doc 请先另存为 .docx。不上传则按「导思议展评」默认课型框架生成。</p>
      </div>

      <div className="card">
        <label htmlFor="supplementary">其他补充</label>
        <textarea
          id="supplementary"
          placeholder="例如：课时长度 45 分钟、侧重情境导入、需要课堂小测页……"
          value={supplementary}
          onChange={(e) => setSupplementary(e.target.value)}
        />
      </div>

      <div className="card">
        <div className="grid2">
          <div>
            <label htmlFor="provider">大模型服务</label>
            <select id="provider" value={provider} onChange={(e) => onProviderChange(e.target.value as Provider)}>
              <option value="dashscope">阿里云百炼 / 通义千问（默认）</option>
              <option value="openai">OpenAI 兼容（官方 OpenAI）</option>
              <option value="deepseek">DeepSeek（OpenAI 兼容）</option>
              <option value="anthropic">Anthropic Claude</option>
              <option value="custom_openai">自定义 OpenAI 兼容接口</option>
            </select>
          </div>
          <div>
            <label htmlFor="model">模型名</label>
            {provider === "custom_openai" ? (
              <input
                id="model"
                type="text"
                placeholder="例如 glm-4、你的部署模型 id"
                value={model}
                onChange={(e) => setModel(e.target.value)}
              />
            ) : (
              <select id="model" value={model} onChange={(e) => setModel(e.target.value)}>
                {PROVIDER_MODELS[provider].map((m) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
              </select>
            )}
          </div>
        </div>
        {provider === "custom_openai" && (
          <div style={{ marginTop: "1rem" }}>
            <label htmlFor="base">Base URL（不含 /v1）</label>
            <input
              id="base"
              type="text"
              placeholder="https://your-host.example.com"
              value={customBaseUrl}
              onChange={(e) => setCustomBaseUrl(e.target.value)}
            />
            <p className="hint">或在服务器环境变量 CUSTOM_API_BASE 中配置；此处填写会随请求传入（便于多环境）。</p>
          </div>
        )}
      </div>

      <button type="button" className="btn" disabled={loading || (provider === "custom_openai" && !model.trim())} onClick={submit}>
        {loading ? "正在调用大模型并生成 PPT…" : "生成并下载 PPTX"}
      </button>
      {error && <p className="err">{error}</p>}
    </>
  );
}

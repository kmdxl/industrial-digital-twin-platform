import { useEffect, useMemo, useRef, useState } from "react";
import {
  Activity, Boxes, CalendarDays, ChevronDown, CircleHelp, Factory,
  GitBranch, Globe2, Layers3, LayoutDashboard, ListTree, Network,
  PanelRight, Settings2, ShieldCheck, UserRound, Workflow
} from "lucide-react";
import type { LucideIcon } from "lucide-react";

type Snapshot = {
  factoryName: string; selectedLine: string; view: string; modelState: string;
  lineCount: number; nodeCount: number; stationCount: number; bufferCount: number;
  connectionCount: number; calendarRows: number; isReady: boolean; isAuthenticated: boolean; language: "ar" | "en";
};

const EMPTY: Snapshot = {
  factoryName: "", selectedLine: "", view: "", modelState: "", lineCount: 0,
  nodeCount: 0, stationCount: 0, bufferCount: 0, connectionCount: 0,
  calendarRows: 0, isReady: false, isAuthenticated: false, language: "ar"
};

function readSnapshot(): Snapshot {
  const byId = (id: string) => document.getElementById(id);
  const board = byId("model-board");
  const nodes = board ? Array.from(board.querySelectorAll<SVGGElement>(".board-node")) : [];
  const lineSelect = byId("line-select") as HTMLSelectElement | null;
  const viewSelect = byId("model-view-select") as HTMLSelectElement | null;
  const workspace = byId("factory-workspace");
  const accountPanel = byId("account-panel");
  const calendarRows = byId("calendar-row-list");
  return {
    factoryName: byId("board-factory-name")?.textContent?.trim() || "",
    selectedLine: lineSelect?.selectedOptions[0]?.textContent?.trim() || "",
    view: viewSelect?.selectedOptions[0]?.textContent?.trim() || "",
    modelState: byId("board-state")?.textContent?.trim() || "",
    lineCount: lineSelect?.options.length || 0,
    nodeCount: nodes.length,
    stationCount: nodes.filter(node => node.classList.contains("kind-station")).length,
    bufferCount: nodes.filter(node => node.classList.contains("kind-buffer")).length,
    connectionCount: board?.querySelectorAll(".flow-edge").length || 0,
    calendarRows: calendarRows?.querySelectorAll(":scope > .calendar-row").length || 0,
    isReady: Boolean(workspace && !workspace.hidden),
    isAuthenticated: accountPanel?.getAttribute("data-authenticated") === "true",
    language: document.documentElement.lang === "en" ? "en" : "ar"
  };
}

function useSnapshot() {
  const [snapshot, setSnapshot] = useState<Snapshot>(EMPTY);
  useEffect(() => {
    let previous = "";
    const sync = () => {
      const next = readSnapshot();
      const signature = JSON.stringify(next);
      if (signature !== previous) { previous = signature; setSnapshot(next); }
    };
    sync();
    const observer = new MutationObserver(sync);
    observer.observe(document.body, { subtree: true, childList: true, attributes: true, characterData: true });
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ["lang", "dir"] });
    return () => observer.disconnect();
  }, []);
  return snapshot;
}

function LegacySlots() {
  useEffect(() => {
    const move = (selector: string, targetSelector: string) => {
      const node = document.querySelector<HTMLElement>(selector);
      const target = document.querySelector<HTMLElement>(targetSelector);
      if (node && target && node.parentElement !== target) target.appendChild(node);
    };
    move(".topbar .brand", ".brand-anchor");
    move("#language-toggle", ".language-anchor");
    move("#system-status", ".status-anchor");
    move(".hero", ".legacy-hero-anchor");
    move("#setup-panel", ".legacy-auth-anchor");
    move("#login-panel", ".legacy-auth-anchor");
    move("#account-panel", ".account-anchor");
    move("#factory-workspace", ".legacy-workspace-anchor");
    move("#board-panel .inspector", ".legacy-inspector-anchor");
    move("#calendar-panel", ".legacy-calendar-anchor");
    move("#message", ".legacy-message-anchor");
    move("#legacy-staging footer", ".legacy-footer-anchor");
  }, []);
  return null;
}

type MetricProps = { label: string; value: string | number; detail: string; icon: LucideIcon };
function Metric({ label, value, detail, icon: Icon }: MetricProps) {
  return <article className="metric-card">
    <span className="metric-icon"><Icon size={16} strokeWidth={1.8} aria-hidden="true" /></span>
    <div className="metric-copy"><span className="metric-label">{label}</span><strong className="metric-value">{value}</strong><span className="metric-detail">{detail}</span></div>
  </article>;
}
function ratioClass(value: number, total: number) {
  const ratio = total ? Math.round(value / total * 10) * 10 : 0;
  return `bar-width-${Math.max(0, Math.min(100, ratio))}`;
}

type AccountMenuProps = { authenticated: boolean; language: "ar" | "en" };

function AccountMenu({ authenticated, language }: AccountMenuProps) {
  const [open, setOpen] = useState(false);
  const triggerRef = useRef<HTMLButtonElement | null>(null);

  useEffect(() => {
    const panel = document.getElementById("account-panel");
    if (panel) panel.hidden = !authenticated || !open;
  }, [authenticated, open]);

  useEffect(() => {
    if (!authenticated) setOpen(false);
  }, [authenticated]);

  useEffect(() => {
    if (!authenticated || !open) return;
    const anchor = document.querySelector<HTMLElement>(".account-anchor");
    if (!anchor) return;

    const handlePointerDown = (event: PointerEvent) => {
      if (event.target instanceof Node && !anchor.contains(event.target)) setOpen(false);
    };
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setOpen(false);
      triggerRef.current?.focus();
    };

    document.addEventListener("pointerdown", handlePointerDown, true);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("pointerdown", handlePointerDown, true);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [authenticated, open]);

  if (!authenticated) return null;

  return (
    <button
      ref={triggerRef}
      className="account-trigger"
      type="button"
      aria-label={language === "ar" ? "قائمة الحساب" : "Account menu"}
      aria-haspopup="dialog"
      aria-expanded={open}
      aria-controls="account-panel"
      title={language === "ar" ? "الحساب" : "Account"}
      onClick={() => setOpen(value => !value)}
    >
      <UserRound size={16} aria-hidden="true" />
      <ChevronDown size={12} aria-hidden="true" />
    </button>
  );
}

export function DashboardApp() {
  const snapshot = useSnapshot();
  const ar = snapshot.language === "ar";
  const copy = useMemo(() => ar ? {
    overview: "نظرة عامة على النموذج", modelOnly: "بيانات هيكلية، وليست قياسات تشغيلية",
    selectedLine: "خط الإنتاج المحدد", lines: "خطوط الإنتاج", stations: "المحطات الظاهرة",
    buffers: "المخازن الظاهرة", links: "وصلات التدفق", topology: "بنية خط الإنتاج",
    topologyHint: "ملخص مباشر من النموذج الحالي", structure: "تكوين النموذج",
    revision: "إصدار النموذج", calendar: "تقويم الإنتاج", navigation: "التنقل",
    dashboard: "لوحة المصنع", model: "النموذج", schedule: "التقويم",
    settings: "الإعدادات", help: "المساعدة", local: "تشغيل محلي",
    empty: "سجّل الدخول لعرض بيانات المصنع.", noLine: "لا يوجد خط محدد",
    nodes: "عقد النموذج", footer: "منصة محلية · لا توجد أوامر تحكم بالمعدات",
    inspector: "خصائص العنصر", source: "المصدر: نموذج المصنع المحفوظ",
    calendarNote: "الورديات والاستثناءات المحفوظة"
  } : {
    overview: "Model overview", modelOnly: "Structural data, not operating telemetry",
    selectedLine: "Selected production line", lines: "Production lines",
    stations: "Visible stations", buffers: "Visible buffers", links: "Flow connections",
    topology: "Production-line structure", topologyHint: "Live summary of the current model",
    structure: "Model composition", revision: "Model revision",
    calendar: "Production calendar", navigation: "Navigation",
    dashboard: "Factory dashboard", model: "Model", schedule: "Calendar",
    settings: "Settings", help: "Help", local: "On-premise",
    empty: "Sign in to view factory data.", noLine: "No line selected",
    nodes: "Model nodes", footer: "Local platform · No equipment control commands",
    inspector: "Asset properties", source: "Source: saved factory model",
    calendarNote: "Saved shifts and exceptions"
  }, [ar]);

  const goTo = (id: string) => document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "center" });

  return <div className="idtp-scene">
    <div className="industrial-backdrop" aria-hidden="true"><span className="backdrop-beam beam-one" /><span className="backdrop-beam beam-two" /><span className="backdrop-grid" /></div>
    <div className="idtp-frame">
      <LegacySlots />
      <header className="idtp-header">
        <div className="idtp-brand"><div className="brand-anchor" /><div className="brand-caption"><span>INDUSTRIAL DIGITAL TWIN</span><small>{copy.local} · IDTP</small></div></div>
        <div className="header-model-state"><span className="online-indicator" /><div><strong>{snapshot.factoryName || "IDTP"}</strong><small>{snapshot.selectedLine || copy.noLine}</small></div><ChevronDown size={15} aria-hidden="true" /></div>
        <div className="header-tools"><div className="status-anchor" /><div className="language-anchor" /><div className="account-anchor"><AccountMenu authenticated={snapshot.isAuthenticated} language={snapshot.language} /></div></div>
      </header>
      <div className="model-ruler">
        <div className="ruler-title"><span className="ruler-kicker">FACTORY MODEL</span><strong>{snapshot.view || copy.overview}</strong></div>
        <div className="ruler-track" aria-label={copy.revision}>
          <span className="ruler-segment is-complete"><i /><small>{ar ? "المصنع" : "Factory"}</small></span>
          <span className="ruler-segment is-active"><i /><small>{ar ? "النموذج" : "Model"}</small></span>
          <span className="ruler-segment"><i /><small>{ar ? "النشر" : "Publish"}</small></span>
        </div>
        <div className="ruler-state"><span className="state-dot" />{snapshot.modelState || copy.empty}</div>
      </div>
      <div className={`dashboard-grid ${snapshot.isReady ? "is-ready" : "is-guest"}`}>
        <nav className="side-rail" aria-label={copy.navigation}>
          <button className="rail-button is-active" type="button" aria-label={copy.dashboard} title={copy.dashboard} onClick={() => goTo("factory-workspace")}><LayoutDashboard size={18} /></button>
          <button className="rail-button" type="button" aria-label={copy.model} title={copy.model} onClick={() => goTo("board-panel")}><Workflow size={18} /></button>
          <button className="rail-button" type="button" aria-label={copy.schedule} title={copy.schedule} onClick={() => goTo("calendar-panel")}><CalendarDays size={18} /></button>
          <button className="rail-button" type="button" aria-label={copy.settings} title={copy.settings} onClick={() => goTo("admin-factory-panel")}><Settings2 size={18} /></button>
          <span className="rail-spacer" />
          <button className="rail-button" type="button" aria-label={copy.help} title={copy.help} onClick={() => goTo("message")}><CircleHelp size={18} /></button>
          <span className="rail-footprint"><ShieldCheck size={16} /></span>
        </nav>
        <main className="dashboard-main">
          <section className={`welcome-zone ${snapshot.isReady ? "is-ready" : ""}`}><div className="legacy-hero-anchor" /><div className="legacy-auth-anchor" /></section>
          <section className="workspace-zone"><div className="legacy-workspace-anchor" /></section>
        </main>
        <aside className="dashboard-aside">
          <section className="glass-panel overview-panel">
            <div className="section-heading"><span className="section-icon"><Activity size={17} /></span><div><strong>{copy.overview}</strong><small>{copy.modelOnly}</small></div><span className="panel-live"><i /></span></div>
            <div className="overview-primary"><span>{copy.selectedLine}</span><strong title={snapshot.selectedLine}>{snapshot.selectedLine || copy.noLine}</strong></div>
            <div className="metrics-grid">
              <Metric label={copy.lines} value={snapshot.lineCount} detail={ar ? "ضمن المصنع" : "in this factory"} icon={Factory} />
              <Metric label={copy.stations} value={snapshot.stationCount} detail={copy.nodes} icon={Boxes} />
              <Metric label={copy.buffers} value={snapshot.bufferCount} detail={copy.nodes} icon={Layers3} />
              <Metric label={copy.links} value={snapshot.connectionCount} detail={ar ? "بين العناصر" : "between nodes"} icon={GitBranch} />
            </div>
          </section>
          <section className="glass-panel topology-panel">
            <div className="section-heading"><span className="section-icon"><Network size={17} /></span><div><strong>{copy.topology}</strong><small>{copy.topologyHint}</small></div></div>
            <div className="topology-flow" dir="ltr">
              <span className="topology-node node-line"><Factory size={14} /><small>{ar ? "الخط" : "Line"}</small></span><span className="topology-connector" />
              <span className="topology-node node-station"><Workflow size={14} /><small>{snapshot.stationCount} {ar ? "محطة" : "stations"}</small></span><span className="topology-connector" />
              <span className="topology-node node-buffer"><Boxes size={14} /><small>{snapshot.bufferCount} {ar ? "مخزن" : "buffers"}</small></span>
            </div>
            <div className="topology-foot"><span>{copy.revision}</span><strong>{snapshot.view || "—"}</strong></div>
          </section>
          <section className="inspector-wrap"><div className="aside-label"><PanelRight size={15} />{copy.inspector}</div><div className="legacy-inspector-anchor" /></section>
        </aside>
        <section className="dashboard-bottom">
          <div className="calendar-wrap">
            <div className="bottom-heading"><span className="section-icon"><CalendarDays size={16} /></span><div><strong>{copy.calendar}</strong><small>{copy.calendarNote}</small></div><span className="bottom-value">{snapshot.calendarRows}</span></div>
            <div className="legacy-calendar-anchor" />
          </div>
          <div className="structure-wrap">
            <div className="bottom-heading"><span className="section-icon"><ListTree size={16} /></span><div><strong>{copy.structure}</strong><small>{copy.source}</small></div></div>
            <div className="structure-bars">
              <div><span>{ar ? "المحطات" : "Stations"}</span><div className="bar-track"><i className={`station-bar ${ratioClass(snapshot.stationCount, snapshot.nodeCount)}`} /></div><strong>{snapshot.stationCount}</strong></div>
              <div><span>{ar ? "المخازن" : "Buffers"}</span><div className="bar-track"><i className={`buffer-bar ${ratioClass(snapshot.bufferCount, snapshot.nodeCount)}`} /></div><strong>{snapshot.bufferCount}</strong></div>
              <div className="structure-summary"><span>{copy.nodes}</span><strong>{snapshot.nodeCount}</strong><span className="structure-dot" /><span>{copy.links}</span><strong>{snapshot.connectionCount}</strong></div>
            </div>
          </div>
        </section>
      </div>
      <footer className="idtp-footer"><div className="legacy-message-anchor" /><div className="footer-copy"><Globe2 size={13} /><span>{copy.footer}</span></div><div className="legacy-footer-anchor" /></footer>
    </div>
  </div>;
}
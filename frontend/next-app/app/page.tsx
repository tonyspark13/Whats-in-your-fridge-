"use client";

import {
  AlertCircle, ArrowDown, ArrowUp, BookOpen, Check, CheckCircle2, Clock3,
  Database, Plus, RefreshCw, Save, Search, ShieldCheck, Trash2, X
} from "lucide-react";
import { FormEvent, useEffect, useMemo, useState } from "react";
import { createSession, getRecipes, getRecommendations, getSeafoodTimer, getSessions } from "../lib/api";
import type { CookingSession, Recommendation, Recipe, SeafoodTimerResult } from "../lib/types";

type PantryCategory = { id: string; label: string; items: string[] };

const pantryCategorySeed: PantryCategory[] = [
  { id: "protein", label: "肉禽蛋", items: ["鸡蛋", "猪肉", "鸡肉", "猪排骨", "牛肉", "牛腩", "羊肉", "鸡翅", "鸡腿肉", "鸭肉", "牛肉末", "牛肉片", "牛里脊", "猪肉末", "腊肠", "鸡胸肉", "黄牛肉", "整鸡", "皮蛋", "咸蛋"] },
  { id: "seafood", label: "水产", items: ["虾仁", "大虾", "花蛤", "鱼片", "黄鱼", "带鱼", "紫菜", "螃蟹", "鱼", "鲫鱼", "扇贝", "海带", "虾皮", "鱿鱼", "草鱼片", "鱼头", "鲈鱼", "鲳鱼"] },
  { id: "vegetable", label: "蔬菜水果", items: ["青椒", "土豆", "番茄", "辣椒", "西兰花", "冬瓜", "茄子", "萝卜", "丝瓜", "四季豆", "生菜", "青菜", "韭菜", "黄瓜", "油麦菜", "玉米", "白菜", "芹菜", "蒜苔", "豆角", "小米椒", "山药", "玉米粒", "胡萝卜", "苦瓜", "莲藕", "豆芽", "香椿"] },
  { id: "soy_mushroom", label: "蛋奶豆菌", items: ["豆腐", "豆腐皮", "腐竹", "香菇", "木耳", "蘑菇"] },
  { id: "staple", label: "主食杂粮", items: ["米饭", "粉丝", "面条", "意面", "米粉", "河粉", "面粉", "板栗", "腰果", "薏米"] },
  { id: "aromatic", label: "葱姜香草", items: ["葱", "姜", "蒜", "洋葱", "小葱", "青蒜", "葱花", "九层塔", "梅干菜", "榨菜", "酸菜", "酸萝卜", "菠萝"] },
  { id: "seasoning", label: "调味香料", items: ["盐", "糖", "生抽", "料酒", "米酒", "香醋", "老抽", "蚝油", "豆瓣酱", "番茄酱", "泡椒", "咖喱块", "剁椒", "椒盐", "甜面酱", "腐乳", "鸡精", "味精", "干辣椒", "花椒", "孜然粉", "黑胡椒", "白胡椒", "高汤", "啤酒", "蜂蜜", "白芝麻"] },
  { id: "oil", label: "油脂", items: ["食用油", "红油", "香油", "芝麻油", "黄油", "橄榄油"] },
  { id: "other", label: "其他", items: [] }
];
const pantryExcludedIngredients = new Set([
  "水", "清水", "热水", "冷水", "温水", "开水", "冰水",
  "盐水", "意大利面淀粉水", "其他任意蔬菜", "蔬菜",
  "香料", "中国香料", "印度综合香料", "印度综合鸡肉调味料",
  "土耳其香料混合物", "自选调味料", "自选调味料、欧芹"
]);
const cookingMethods = ["炒", "煎", "炸", "蒸", "烤", "红烧", "炖", "煮", "凉拌", "腌制"];
const seafoodKinds = ["黄鱼", "带鱼", "鲈鱼", "虾", "螃蟹", "贝类", "海螺"];
const seafoodMethods = ["蒸", "煎", "红烧", "煮"];

export default function Page() {
  const [recipes, setRecipes] = useState<Recipe[]>([]);
  const [selectedRecipe, setSelectedRecipe] = useState("");
  const [recipeQuery, setRecipeQuery] = useState("");
  const [pantry, setPantry] = useState<string[]>(["鸡蛋", "番茄", "豆腐", "青椒", "猪肉"]);
  const [pantryInput, setPantryInput] = useState("");
  const [activePantryCategory, setActivePantryCategory] = useState<string>(pantryCategorySeed[0].id);
  const [recommendations, setRecommendations] = useState<Recommendation[]>([]);
  const [activeMethod, setActiveMethod] = useState("炒");
  const [servings, setServings] = useState("2");
  const [rating, setRating] = useState(8);
  const [improvement, setImprovement] = useState("");
  const [sessions, setSessions] = useState<CookingSession[]>([]);
  const [selectedSession, setSelectedSession] = useState<CookingSession | null>(null);
  const [saveState, setSaveState] = useState<"idle" | "saving" | "saved" | "error">("idle");
  const [diyName, setDiyName] = useState("");
  const [diyIngredients, setDiyIngredients] = useState<string[]>([]);
  const [diyIngredientInput, setDiyIngredientInput] = useState("");
  const [diySteps, setDiySteps] = useState<string[]>([]);
  const [diyStepInput, setDiyStepInput] = useState("");
  const [diySaveState, setDiySaveState] = useState<"idle" | "saving" | "saved" | "error" | "invalid">("idle");
  const [connection, setConnection] = useState<"loading" | "api" | "fallback">("loading");
  const [connectionMessage, setConnectionMessage] = useState("");
  const [seafoodKind, setSeafoodKind] = useState("黄鱼");
  const [seafoodMethod, setSeafoodMethod] = useState("蒸");
  const [seafoodWeight, setSeafoodWeight] = useState(600);
  const [seafood, setSeafood] = useState<SeafoodTimerResult | null>(null);
  const [timerLoading, setTimerLoading] = useState(false);
  const [toolboxMenuOpen, setToolboxMenuOpen] = useState(false);
  const [toolboxOpen, setToolboxOpen] = useState(false);
  const [activeToolboxTool, setActiveToolboxTool] = useState<"seafood" | "gelato" | "sourdough">("seafood");

  useEffect(() => { void loadWorkspace(); }, []);

  useEffect(() => {
    if (!pantry.length) {
      setRecommendations([]);
      return;
    }
    void getRecommendations(pantry).then(setRecommendations);
  }, [pantry]);

  const recipe = useMemo(() => recipes.find((item) => item.name === selectedRecipe) ?? recipes[0], [recipes, selectedRecipe]);
  const filteredRecipes = useMemo(() => {
    const query = recipeQuery.trim().toLowerCase();
    if (!query) return recipes;
    return recipes.filter((item) => [item.name, ...item.cuisines, ...item.categories, ...item.ingredients.core]
      .some((value) => value.toLowerCase().includes(query)));
  }, [recipeQuery, recipes]);
  const confidence = reliabilityConfidence(recipe);
  const pantryCategories = useMemo(() => buildPantryCategories(recipes), [recipes]);
  const pantryLibrary = useMemo(() => new Set(pantryCategories.flatMap((category) => category.items)), [pantryCategories]);
  const pantryQuery = pantryInput.trim().toLocaleLowerCase("zh-CN");
  const visiblePantryItems = useMemo(() => {
    if (pantryQuery) {
      return [...new Set(pantryCategories.flatMap((category) => category.items))]
        .filter((item) => item.toLocaleLowerCase("zh-CN").includes(pantryQuery))
        .slice(0, 120);
    }
    return pantryCategories.find((category) => category.id === activePantryCategory)?.items ?? pantryCategories[0]?.items ?? [];
  }, [activePantryCategory, pantryCategories, pantryQuery]);
  const selectedSessionRecipe = useMemo(
    () => recipes.find((item) => item.name === selectedSession?.name),
    [recipes, selectedSession]
  );
  const selectedSessionIngredients = selectedSession?.ingredients
    ?? selectedSession?.pantry
    ?? (selectedSessionRecipe ? recipeIngredientList(selectedSessionRecipe) : []);
  const selectedSessionFlow = selectedSession?.flow ?? selectedSessionRecipe?.flow ?? [];

  async function loadWorkspace() {
    setConnection("loading");
    const result = await getRecipes();
    setRecipes(result.recipes);
    setSelectedRecipe((current) => current || result.recipes[0]?.name || "");
    setConnection(result.mode);
    setConnectionMessage(result.message ?? "");
    if (result.mode === "api") {
      try { setSessions(await getSessions()); } catch { setSessions([]); }
    }
    await updateTimer("黄鱼", 600, "蒸");
  }

  function selectRecipe(name: string) {
    setSelectedRecipe(name);
    const next = recipes.find((item) => item.name === name);
    setActiveMethod(next?.methods[0] ?? "炒");
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function togglePantry(item: string) {
    setPantry((current) => current.includes(item) ? current.filter((value) => value !== item) : [...current, item]);
  }

  function selectPantryCategory(categoryId: string) {
    setActivePantryCategory(categoryId);
    setPantryInput("");
  }

  function addPantry(event: FormEvent) {
    event.preventDefault();
    const item = pantryInput.trim();
    if (item && !pantry.includes(item)) setPantry((current) => [...current, item]);
    setPantryInput("");
  }

  async function saveCookingRecord() {
    if (!recipe || connection !== "api") return;
    setSaveState("saving");
    const record: CookingSession = {
      name: recipe.name, method: activeMethod, servings, rating,
      improvement: improvement.trim(), pantry, ingredients: recipeIngredientList(recipe),
      flow: recipe.flow, source: "recipe", recipe_confidence: confidence ?? undefined
    };
    try {
      const id = await createSession(record);
      const savedRecord = { ...record, id, cooked_at: new Date().toISOString() };
      setSessions((current) => [savedRecord, ...current].slice(0, 100));
      setSelectedSession(savedRecord);
      setImprovement("");
      setSaveState("saved");
      window.setTimeout(() => setSaveState("idle"), 2200);
    } catch { setSaveState("error"); }
  }

  function addDiyIngredient(event: FormEvent) {
    event.preventDefault();
    const ingredient = diyIngredientInput.trim();
    if (ingredient) setDiyIngredients((current) => current.includes(ingredient) ? current : [...current, ingredient]);
    setDiyIngredientInput("");
    setDiySaveState("idle");
  }

  function usePantryForDiy() {
    setDiyIngredients((current) => [...new Set([...current, ...pantry])]);
    setDiySaveState("idle");
  }

  function addDiyStep(event: FormEvent) {
    event.preventDefault();
    const step = diyStepInput.trim();
    if (step) setDiySteps((current) => [...current, step]);
    setDiyStepInput("");
    setDiySaveState("idle");
  }

  function updateDiyStep(index: number, value: string) {
    setDiySteps((current) => current.map((step, stepIndex) => stepIndex === index ? value : step));
    setDiySaveState("idle");
  }

  function moveDiyStep(index: number, direction: -1 | 1) {
    const target = index + direction;
    if (target < 0 || target >= diySteps.length) return;
    setDiySteps((current) => {
      const next = [...current];
      [next[index], next[target]] = [next[target], next[index]];
      return next;
    });
  }

  async function saveDiyRecipe() {
    const name = diyName.trim();
    const flow = diySteps.map((step) => step.trim()).filter(Boolean);
    if (!name || !diyIngredients.length || !flow.length) {
      setDiySaveState("invalid");
      return;
    }
    if (connection !== "api") {
      setDiySaveState("error");
      return;
    }
    setDiySaveState("saving");
    const record: CookingSession = {
      name,
      method: "DIY",
      servings,
      ingredients: diyIngredients,
      pantry: diyIngredients,
      flow,
      source: "diy",
    };
    try {
      const id = await createSession(record);
      const savedRecord = { ...record, id, cooked_at: new Date().toISOString() };
      setSessions((current) => [savedRecord, ...current].slice(0, 100));
      setSelectedSession(savedRecord);
      setDiySaveState("saved");
      window.setTimeout(() => setDiySaveState("idle"), 2200);
    } catch { setDiySaveState("error"); }
  }

  async function updateTimer(kind = seafoodKind, weight = seafoodWeight, method = seafoodMethod) {
    setTimerLoading(true);
    try { setSeafood(await getSeafoodTimer(kind, weight, method)); }
    finally { setTimerLoading(false); }
  }

  function openToolbox(tool: "seafood" | "gelato" | "sourdough") {
    setActiveToolboxTool(tool);
    setToolboxMenuOpen(false);
    setToolboxOpen(true);
  }

  return (
    <main className="page">
      <header className="topbar">
        <div className="brand"><h1><span className="brand-zh">冰箱里有什么？</span><span className="brand-en">WHATS IN YOUR FRIDGE</span></h1></div>
        <div className="statusbar">
          <span><Database size={15} />{recipes.length} recipes</span>
          <span className={`connection ${connection}`}>
            {connection === "loading" ? <RefreshCw size={15} className="spin" /> : connection === "api" ? <CheckCircle2 size={15} /> : <AlertCircle size={15} />}
            {connection === "loading" ? "连接中" : connection === "api" ? "SQLite 已连接" : "Seed 离线模式"}
          </span>
          <button type="button" className={`toolbox-menu-trigger${toolboxOpen ? "" : " active"}`} onClick={() => { setToolboxOpen(false); setToolboxMenuOpen(false); }}>主功能界面</button>
          <div className="toolbox-menu">
            <button type="button" className={`toolbox-menu-trigger${toolboxOpen ? " active" : ""}`} aria-expanded={toolboxMenuOpen} aria-haspopup="menu" onClick={() => setToolboxMenuOpen((current) => !current)}>工具箱</button>
            {toolboxMenuOpen && <div className="toolbox-submenu" role="menu"><button type="button" role="menuitem" onClick={() => openToolbox("seafood")}>海鲜计时</button><button type="button" role="menuitem" onClick={() => openToolbox("gelato")}>Gelato Calculator</button><button type="button" role="menuitem" onClick={() => openToolbox("sourdough")}>Sourdough Calculator</button></div>}
          </div>
          <button className="icon-button" onClick={() => void loadWorkspace()} aria-label="刷新数据" title="刷新数据"><RefreshCw size={17} /></button>
        </div>
      </header>

      {connection === "fallback" && <div className="notice warning"><AlertCircle size={17} /><span>后端暂不可用，当前显示内置的 12 条示例数据。{connectionMessage}</span></div>}

      {toolboxOpen && <section className="toolbox-panel">
        <div className="toolbox-panel-heading"><div><span className="eyebrow">工具箱</span><h2>{activeToolboxTool === "seafood" ? "海鲜计时" : activeToolboxTool === "gelato" ? "Gelato Calculator" : "Sourdough Calculator"}</h2></div><button type="button" className="icon-button" onClick={() => setToolboxOpen(false)} aria-label="关闭工具箱" title="关闭"><X size={17} /></button></div>
        {activeToolboxTool === "seafood" ? <div className="toolbox-content">
          <div className="timer-controls">
            <label className="field"><span>品类</span><select value={seafoodKind} onChange={(event) => setSeafoodKind(event.target.value)}>{seafoodKinds.map((kind) => <option key={kind}>{kind}</option>)}</select></label>
            <label className="field"><span>方式</span><select value={seafoodMethod} onChange={(event) => setSeafoodMethod(event.target.value)}>{seafoodMethods.map((method) => <option key={method}>{method}</option>)}</select></label>
            <label className="field"><span>重量（克）</span><input type="number" min="50" max="5000" step="50" value={seafoodWeight} onChange={(event) => setSeafoodWeight(Number(event.target.value))} /></label>
          </div>
          <div className="toolbox-result">
            <button className="secondary-button" onClick={() => void updateTimer()} disabled={timerLoading}>{timerLoading ? <RefreshCw size={17} className="spin" /> : <Clock3 size={17} />}计算时间</button>
            {seafood && <div className="timer-result"><div><span>建议时间</span><strong>{seafood.suggested_minutes[0]}–{seafood.suggested_minutes[1]} 分钟</strong></div><div className="mini-flow">{seafood.flow.map((step) => <span key={step}>{step}</span>)}</div></div>}
          </div>
        </div> : <div className="gelato-tool"><iframe src={`/gelato-calculator.html?embed=1&tool=${activeToolboxTool}`} title={activeToolboxTool === "gelato" ? "Gelato Calculator" : "Sourdough Calculator"} /></div>}
      </section>}

      <section className={`workspace-grid${toolboxOpen ? " toolbox-hidden" : ""}`} aria-hidden={toolboxOpen}>
        <section className="tool recommendations">
          <SectionTitle title="食材匹配" />
          <form className="add-pantry" onSubmit={addPantry}><input value={pantryInput} onChange={(event) => setPantryInput(event.target.value)} placeholder="搜索或添加冰箱食材" aria-label="搜索或添加冰箱食材" /><button className="icon-button" type="submit" aria-label="添加食材" title="添加食材"><Plus size={18} /></button></form>
          <div className="pantry-selection">
            <div className="pantry-selection-heading"><strong>已选食材 <span>{pantry.length}</span></strong>{pantry.length > 0 && <button type="button" onClick={() => setPantry([])}><X size={14} />清空</button>}</div>
            <div className="chips selected-pantry-chips">
              {pantry.map((item) => <button key={item} className={`chip selected${pantryLibrary.has(item) ? "" : " custom-chip"}`} onClick={() => togglePantry(item)}>{item}<X size={13} /></button>)}
              {!pantry.length && <span className="pantry-empty">还没有选择食材</span>}
            </div>
          </div>
          <div className="pantry-library">
            <div className="pantry-tabs" role="tablist" aria-label="食材分类">
              {pantryCategories.map((category) => <button key={category.id} type="button" role="tab" aria-selected={category.id === activePantryCategory} className={category.id === activePantryCategory ? "active" : ""} onClick={() => selectPantryCategory(category.id)}>{category.label}<span>{category.items.length}</span></button>)}
            </div>
            <div className="chips pantry-chips" role="tabpanel">
              {visiblePantryItems.map((item) => <button key={item} className={pantry.includes(item) ? "chip selected" : "chip"} onClick={() => togglePantry(item)}>{pantry.includes(item) && <Check size={12} />}{item}</button>)}
              {!visiblePantryItems.length && <span className="pantry-empty">没有匹配的食材</span>}
            </div>
          </div>
          <div className="result-list">
            {recommendations.slice(0, 6).map((item, index) => (
              <button className="result" key={item.recipe.name} onClick={() => selectRecipe(item.recipe.name)}>
                <span className="rank">{index + 1}</span><span className="result-body"><strong>{item.recipe.name}</strong><small>{item.recipe.categories.join(" / ")} · {item.recipe.time_minutes} 分钟</small><span className="tags">
                  {item.match.matched.slice(0, 4).map((value, tagIndex) => <span className="tag good" key={`${value}-${tagIndex}`}><Check size={12} />{value}</span>)}
                  {[...item.match.missing_core, ...item.match.missing_important].slice(0, 3).map((value, tagIndex) => <span className="tag miss" key={`${value}-${tagIndex}`}>缺 {value}</span>)}
                </span></span><span className="score">{item.match.score}</span>
              </button>
            ))}
            {!recommendations.length && <EmptyState text="选择食材后显示推荐" />}
          </div>
        </section>

        <section className="tool recorder">
          <SectionTitle title="烹饪记录" />
          {connection === "loading" && !recipe ? <LoadingState /> : recipe ? (
            <>
              <div className="recipe-heading">
                <div><span className="eyebrow">当前菜谱</span><h2>{recipe.name}</h2><p>{recipe.cuisines.join(" / ")} · {recipe.categories.join(" / ")} · {recipe.time_minutes} 分钟</p></div>
                <ReliabilityBadge recipe={recipe} />
              </div>
              <label className="field"><span>菜谱</span><select value={selectedRecipe} onChange={(event) => selectRecipe(event.target.value)}>{recipes.map((item) => <option key={item.name} value={item.name}>{item.name}</option>)}</select></label>
              <div className="method-row" aria-label="烹饪方式">{cookingMethods.map((method) => <button key={method} className={method === activeMethod ? "active" : ""} onClick={() => setActiveMethod(method)}>{method}</button>)}</div>
              <div className="ingredient-columns">
                <ChoiceGroup title="核心食材" items={recipe.ingredients.core} tone="good" />
                <ChoiceGroup title="重要辅助" items={recipe.ingredients.important} />
                <ChoiceGroup title="调味与油" items={[...recipe.ingredients.seasoning, ...recipe.ingredients.oil]} />
              </div>
              <div className="record-fields">
                <label className="field"><span>份数</span><input type="number" min="1" max="20" value={servings} onChange={(event) => setServings(event.target.value)} /></label>
                <label className="field"><span>评分：{rating}/10</span><input type="range" min="1" max="10" value={rating} onChange={(event) => setRating(Number(event.target.value))} /></label>
              </div>
              <label className="field"><span>本次改进</span><textarea rows={3} value={improvement} onChange={(event) => setImprovement(event.target.value)} placeholder="例如：下次少放一点盐" /></label>
              <button className="primary-button" disabled={connection !== "api" || saveState === "saving"} onClick={() => void saveCookingRecord()}>
                {saveState === "saving" ? <RefreshCw size={17} className="spin" /> : saveState === "saved" ? <Check size={17} /> : <Save size={17} />}
                {saveState === "saving" ? "保存中" : saveState === "saved" ? "已保存" : "保存记录"}
              </button>
              {saveState === "error" && <p className="inline-error">保存失败，请确认后端连接。</p>}
            </>
          ) : <EmptyState text="没有可用菜谱" />}
        </section>

        <section className="tool flow-tool">
          <SectionTitle title="烹饪流程" />
          <FlowList steps={recipe?.flow ?? []} emptyText="暂无流程" />
        </section>

        <section className="tool diy-tool">
          <div className="diy-heading">
            <SectionTitle title="DIY 菜谱" />
            <button type="button" className="secondary-button compact-button" onClick={usePantryForDiy}><Plus size={15} />加入已选食材</button>
          </div>
          <div className="diy-layout">
            <div className="diy-editor">
              <label className="field"><span>菜谱名称</span><input value={diyName} onChange={(event) => { setDiyName(event.target.value); setDiySaveState("idle"); }} placeholder="例如：冰箱清炒杂蔬" /></label>
              <div className="diy-block">
                <strong>食材</strong>
                <form className="inline-add" onSubmit={addDiyIngredient}><input value={diyIngredientInput} onChange={(event) => setDiyIngredientInput(event.target.value)} placeholder="添加食材" aria-label="添加 DIY 食材" /><button className="icon-button" type="submit" aria-label="添加 DIY 食材" title="添加食材"><Plus size={17} /></button></form>
                <div className="chips diy-chips">
                  {diyIngredients.map((ingredient) => <button type="button" key={ingredient} className="chip selected" onClick={() => setDiyIngredients((current) => current.filter((item) => item !== ingredient))}>{ingredient}<X size={13} /></button>)}
                  {!diyIngredients.length && <span className="pantry-empty">尚未添加食材</span>}
                </div>
              </div>
              <div className="diy-block">
                <strong>烹饪步骤</strong>
                <form className="inline-add" onSubmit={addDiyStep}><input value={diyStepInput} onChange={(event) => setDiyStepInput(event.target.value)} placeholder="添加一个步骤" aria-label="添加 DIY 步骤" /><button className="icon-button" type="submit" aria-label="添加 DIY 步骤" title="添加步骤"><Plus size={17} /></button></form>
                <div className="diy-step-list">
                  {diySteps.map((step, index) => (
                    <div className="diy-step-row" key={`diy-step-${index}`}>
                      <span>{index + 1}</span>
                      <input value={step} onChange={(event) => updateDiyStep(index, event.target.value)} aria-label={`DIY 步骤 ${index + 1}`} />
                      <button type="button" className="mini-icon-button" onClick={() => moveDiyStep(index, -1)} disabled={index === 0} aria-label="上移步骤" title="上移"><ArrowUp size={15} /></button>
                      <button type="button" className="mini-icon-button" onClick={() => moveDiyStep(index, 1)} disabled={index === diySteps.length - 1} aria-label="下移步骤" title="下移"><ArrowDown size={15} /></button>
                      <button type="button" className="mini-icon-button danger" onClick={() => setDiySteps((current) => current.filter((_, stepIndex) => stepIndex !== index))} aria-label="删除步骤" title="删除"><Trash2 size={15} /></button>
                    </div>
                  ))}
                  {!diySteps.length && <span className="pantry-empty">尚未添加步骤</span>}
                </div>
              </div>
              <button className="primary-button" type="button" disabled={diySaveState === "saving" || connection !== "api"} onClick={() => void saveDiyRecipe()}>
                {diySaveState === "saving" ? <RefreshCw size={17} className="spin" /> : diySaveState === "saved" ? <Check size={17} /> : <Save size={17} />}
                {diySaveState === "saving" ? "保存中" : diySaveState === "saved" ? "已保存" : "保存 DIY 菜谱"}
              </button>
              {diySaveState === "invalid" && <p className="inline-error">请填写名称，并至少添加一种食材和一个步骤。</p>}
              {diySaveState === "error" && <p className="inline-error">保存失败，请确认后端连接。</p>}
            </div>
            <div className="diy-preview">
              <h3>流程预览</h3>
              <FlowList steps={diySteps.map((step) => step.trim()).filter(Boolean)} emptyText="添加步骤后生成流程" />
            </div>
          </div>
        </section>

        <section className="tool history-tool">
          <SectionTitle title="最近记录" />
          <div className="history-list">
            {sessions.slice(0, 8).map((session, index) => <button type="button" className={`history-row${sessionKey(session, index) === sessionKey(selectedSession) ? " active" : ""}`} key={sessionKey(session, index)} onClick={() => setSelectedSession(session)}><div><strong>{session.name}</strong><span>{session.source === "diy" ? "DIY 菜谱" : session.method} · {formatSessionDate(session.cooked_at)}</span></div><span className="history-open"><BookOpen size={15} />查看</span></button>)}
            {!sessions.length && <EmptyState text={connection === "api" ? "还没有烹饪记录" : "连接 SQLite 后显示记录"} />}
          </div>
          {selectedSession && (
            <div className="session-detail">
              <div className="session-detail-heading"><div><span className="eyebrow">{selectedSession.source === "diy" ? "DIY 菜谱" : "烹饪记录"}</span><h3>{selectedSession.name}</h3></div>{selectedSession.rating != null && <strong>{selectedSession.rating}/10</strong>}</div>
              <dl><div><dt>方式</dt><dd>{selectedSession.method || "-"}</dd></div><div><dt>份数</dt><dd>{selectedSession.servings || "-"}</dd></div><div><dt>时间</dt><dd>{formatSessionDate(selectedSession.cooked_at)}</dd></div></dl>
              <div className="session-section"><strong>食材</strong><div className="tags">{selectedSessionIngredients.map((ingredient) => <span className="tag" key={ingredient}>{ingredient}</span>)}</div></div>
              {selectedSession.improvement && <div className="session-section"><strong>本次改进</strong><p>{selectedSession.improvement}</p></div>}
              <div className="session-section"><strong>流程</strong><FlowList steps={selectedSessionFlow} emptyText="该记录没有流程快照" /></div>
            </div>
          )}
        </section>

        <section className="tool library-tool">
          <div className="library-heading"><SectionTitle title="菜谱库" /><label className="search-box"><Search size={16} /><input value={recipeQuery} onChange={(event) => setRecipeQuery(event.target.value)} placeholder="搜索菜名、菜系或食材" aria-label="搜索菜谱" /></label></div>
          <div className="template-grid">{filteredRecipes.map((item) => <button key={item.name} className={item.name === selectedRecipe ? "template active" : "template"} onClick={() => selectRecipe(item.name)}><span className="template-title"><strong>{item.name}</strong><ReliabilityDot recipe={item} /></span><small>{item.categories.join(" / ")} · {item.time_minutes} 分钟</small><span className="template-core">{item.ingredients.core.join(" · ")}</span></button>)}</div>
          {!filteredRecipes.length && <EmptyState text="没有匹配的菜谱" />}
        </section>
      </section>
    </main>
  );
}

function buildPantryCategories(recipes: Recipe[]): PantryCategory[] {
  const seededCategory = new Map<string, string>();
  const seededOrder = new Map<string, number>();
  pantryCategorySeed.forEach((category) => category.items.forEach((item, index) => {
    seededCategory.set(item, category.id);
    seededOrder.set(item, index);
  }));

  const categoryVotes = new Map<string, Map<string, number>>();
  const levelHints = new Map<string, string>();
  for (const recipe of recipes) {
    for (const level of ["core", "important", "seasoning", "oil"] as const) {
      for (const ingredient of recipe.ingredients[level] ?? []) {
        if (!ingredient || !isSelectablePantryIngredient(ingredient)) continue;
        if (level === "oil") levelHints.set(ingredient, "oil");
        else if (level === "seasoning" && !levelHints.has(ingredient)) levelHints.set(ingredient, "seasoning");
        const ontologyCategory = recipe.ingredient_ontology?.[ingredient]?.category ?? "未分类";
        const votes = categoryVotes.get(ingredient) ?? new Map<string, number>();
        votes.set(ontologyCategory, (votes.get(ontologyCategory) ?? 0) + 1);
        categoryVotes.set(ingredient, votes);
      }
    }
  }

  const buckets = new Map(pantryCategorySeed.map((category) => [category.id, new Set(category.items)]));
  for (const [ingredient, votes] of categoryVotes) {
    const ontologyCategory = [...votes.entries()].sort((a, b) => b[1] - a[1])[0]?.[0] ?? "未分类";
    const categoryId = seededCategory.get(ingredient)
      ?? pantryCategoryFromName(ingredient)
      ?? levelHints.get(ingredient)
      ?? pantryCategoryId(ontologyCategory);
    (buckets.get(categoryId) ?? buckets.get("other"))?.add(ingredient);
  }

  return pantryCategorySeed.map((category) => ({
    id: category.id,
    label: category.label,
    items: [...(buckets.get(category.id) ?? [])].sort((a, b) => {
      const aOrder = seededCategory.get(a) === category.id ? seededOrder.get(a) ?? 999 : 999;
      const bOrder = seededCategory.get(b) === category.id ? seededOrder.get(b) ?? 999 : 999;
      return aOrder - bOrder || a.localeCompare(b, "zh-CN");
    })
  })).filter((category) => category.items.length > 0);
}

function isSelectablePantryIngredient(ingredient: string): boolean {
  const name = ingredient.trim();
  if (!name || pantryExcludedIngredients.has(name)) return false;
  return !/^(适量|少许|其他|调味料|综合调味料)$/.test(name);
}

function pantryCategoryFromName(ingredient: string): string | undefined {
  if (/(鸡蛋|鸭蛋|蛋黄|蛋清|牛奶|奶油|奶酪|酸奶|炼乳|乳酪)/.test(ingredient)) return "soy_mushroom";
  if (/(调味料|香料|肉汁|高汤|汤块|鸡汤|鱼汤|酱|醋|盐|糖|糖浆|蜂蜜|芥末|味噌|咖喱|胡椒粉|辣椒粉|红椒粉|蒜粉|汁)$/.test(ingredient)) return "seasoning";
  if (/(食用油|橄榄油|葵花籽油|芝麻油|香油|红油|猪油|喷雾油)$/.test(ingredient)) return "oil";
  return undefined;
}

function pantryCategoryId(category: string): string {
  if (category === "肉类") return "protein";
  if (category === "水产") return "seafood";
  if (["蔬菜", "水果"].includes(category)) return "vegetable";
  if (["蛋奶豆制品", "菌菇", "坚果种子"].includes(category)) return "soy_mushroom";
  if (["主食", "谷物"].includes(category)) return "staple";
  if (["芳香基础", "腌制菜"].includes(category)) return "aromatic";
  if (["基础调味", "液体调味", "复合调味", "香料", "调味"].includes(category)) return "seasoning";
  if (category === "油脂") return "oil";
  return "other";
}

function SectionTitle({ title }: { title: string }) { return <div className="section-title"><h2>{title}</h2></div>; }
function FlowList({ steps, emptyText }: { steps: string[]; emptyText: string }) {
  if (!steps.length) return <EmptyState text={emptyText} />;
  return <div className="flow">{steps.map((node, index) => <div key={`${node}-${index}`} className="flow-item"><div className="flow-node"><span>{index + 1}</span>{node}</div>{index < steps.length - 1 && <div className="flow-line" />}</div>)}</div>;
}
function ChoiceGroup({ title, items, tone }: { title: string; items: string[]; tone?: "good" }) { return <div className="choice-group"><h3>{title}</h3><div className="tags">{items.map((item, index) => <span key={`${item}-${index}`} className={tone === "good" ? "tag good" : "tag"}>{item}</span>)}</div></div>; }
function ReliabilityBadge({ recipe }: { recipe: Recipe }) {
  const confidence = reliabilityConfidence(recipe);
  if (confidence == null) {
    return <div className="reliability unassessed" title="该菜谱尚未经过研究评估"><ShieldCheck size={17} /><span><small>信息可靠度</small><strong>未评估</strong></span></div>;
  }
  const label = confidence >= 0.85 ? "较高" : confidence >= 0.7 ? "中等" : "有限";
  return <div className={`reliability ${reliabilityTone(confidence)}`} title={`来源：${recipe.source?.type ?? "unknown"}`}><ShieldCheck size={17} /><span><small>信息可靠度</small><strong>{Math.round(confidence * 100)}% · {label}</strong></span></div>;
}
function ReliabilityDot({ recipe }: { recipe: Recipe }) { const confidence = reliabilityConfidence(recipe); return <span className={`reliability-dot ${reliabilityTone(confidence)}`} title={confidence == null ? "可靠度未评估" : `可靠度 ${Math.round(confidence * 100)}%`} />; }
function reliabilityConfidence(recipe?: Recipe): number | null {
  if (recipe?.quality?.confidence != null) return recipe.quality.confidence;
  if (recipe?.source?.type?.startsWith("research_assessed")) return recipe.source.confidence ?? null;
  return null;
}
function reliabilityTone(confidence: number | null): string { return confidence == null ? "unassessed" : confidence >= 0.85 ? "high" : confidence >= 0.7 ? "medium" : "limited"; }
function recipeIngredientList(recipe: Recipe): string[] {
  return [...new Set([
    ...recipe.ingredients.core,
    ...recipe.ingredients.important,
    ...recipe.ingredients.seasoning,
    ...recipe.ingredients.oil,
  ])];
}
function sessionKey(session?: CookingSession | null, index = 0): string {
  return session?.id != null ? `session-${session.id}` : `${session?.name ?? "none"}-${session?.cooked_at ?? index}`;
}
function formatSessionDate(value?: string): string {
  if (!value) return "时间未记录";
  const date = new Date(value.includes("T") ? value : `${value.replace(" ", "T")}Z`);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat("zh-CN", { month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit" }).format(date);
}
function LoadingState() { return <div className="empty"><RefreshCw size={18} className="spin" /><span>正在载入菜谱</span></div>; }
function EmptyState({ text }: { text: string }) { return <div className="empty"><span>{text}</span></div>; }

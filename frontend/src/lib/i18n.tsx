"use client";

import React, { createContext, useCallback, useContext, useEffect } from "react";
import type { NotationFormat, VisualFocusMode } from "./types";

export type Language = "en" | "zh";

const STORAGE_KEY = "music_vibe_lang";

export function isCjkChar(ch: string): boolean {
  const code = ch.charCodeAt(0);
  return (code >= 0x4e00 && code <= 0x9fff) || (code >= 0x3400 && code <= 0x4dbf);
}

export function hasCjk(text: string): boolean {
  for (let i = 0; i < text.length; i++) {
    if (isCjkChar(text[i])) return true;
  }
  return false;
}

/**
 * Count readability units matching backend storyboard/generator.py:
 * 1 English word = 1 unit, 1 CJK character = 0.5 unit (so 22 words ~= 44 CJK chars).
 */
export function countCalloutUnits(text: string): {
  units: number;
  isCjk: boolean;
  cjkChars: number;
  words: number;
} {
  let cjkChars = 0;
  let nonCjk = "";
  const trimmed = text.trim();
  for (let i = 0; i < trimmed.length; i++) {
    const ch = trimmed[i];
    if (isCjkChar(ch)) {
      cjkChars += 1;
      nonCjk += " ";
    } else {
      nonCjk += ch;
    }
  }
  const words = nonCjk.trim()
    ? nonCjk
        .trim()
        .split(/\s+/)
        .filter((tok) => /[A-Za-z0-9]/.test(tok)).length
    : 0;
  return {
    units: words + cjkChars * 0.5,
    isCjk: cjkChars > 0,
    cjkChars,
    words,
  };
}

export const TRANSLATIONS = {
  en: {
    appSubtitle: "Automatic Music Theory & Vocal Studio",
    laptopMode: "Laptop Mode",
    profilesCount: "profiles",
    connectingApi: "Connecting to local API…",
    newOrImport: "New / Import",
    dismiss: "Dismiss",
    studioSessions: "Studio Sessions",
    emptySessionsPrefix: "Upload an audio track or import a saved",
    emptySessionsSuffix: "bundle to begin.",
    stagesUnit: "stages",
    exportBundleTitle: "Download portable .mvibe.zip stage cache",
    exportBundle: "Export .mvibe.zip",
    portableCaches: "Portable Stage Caches",
    portableCachesDesc1: "Download any session as a",
    portableCachesDesc2:
      "bundle and re-upload it later to continue editing without re-running audio MIR.",
    analyzeHeadline: "Analyze a piece of music",
    analyzeSubhead:
      "Generate Western, Jianpu (简谱), and Guitar TAB notation, a grounded music theory & vocal performance essay, and a 4K play-through analysis video draft—all running lightly on your laptop.",
    uploadAudioTab: "Upload Audio / Score",
    importBundleTab: "Import .mvibe.zip Cache",
    chooseAudioFile: "Choose audio file (.wav, .mp3, .flac, .m4a)",
    chooseScoreFile: "Choose MusicXML / MIDI (.musicxml, .xml, .mxl, .mid)",
    chooseBundleFile: "Choose saved stage cache (.mvibe.zip)",
    audioSlotTitle: "Audio Track",
    scoreSlotTitle: "MusicXML / MIDI Score",
    optionalWithScore: "Optional with score",
    optionalWithAudio: "Optional with audio",
    selectedBadge: "Selected",
    uploadAudioHint: "Powers synced playback, stem separation, and vocal acoustics.",
    uploadScoreHint: "Supplies exact notes, meter, chords & tracks (e.g. MuScriptor, MuseScore, DAW).",
    importBundleHint: "Instantly restores verified analysis, essay, overrides, and 4K video draft.",
    browseFile: "Browse file",
    browseAudio: "Browse audio",
    browseScore: "Browse score",
    replaceFile: "Replace",
    clearFile: "Remove",
    hybridModeTitle: "Hybrid Mode (Audio + Score)",
    hybridModeDesc:
      "Exact notes, meter, chords, and polyphonic tracks come from your score while the audio powers synced playback and vocal acoustics.",
    audioOnlyModeTitle: "Audio MIR Mode",
    audioOnlyModeDesc:
      "Runs sequential local MIR on your audio. Add a MusicXML or MIDI file above to pair exact notation in Hybrid Mode.",
    scoreOnlyModeTitle: "Symbolic Score Mode",
    scoreOnlyModeDesc:
      "Analyzes exact notation, harmony, and tracks directly from your score. Add an audio file above for synced playback & vocal acoustics.",
    uploadAnyHint:
      "Upload an audio file, a MusicXML/MIDI score, or both together (you can also drag & drop both files at once).",
    trackTitleLabel: "Track Title (optional)",
    trackTitlePlaceholder: "e.g., Midnight Pop Hook or Autumn Leaves",
    aiModeLabel: "AI Execution Mode",
    aiModeAntigravity: "Antigravity Plugin (Local MCP — No API Key)",
    aiModeGemini: "Gemini Cloud API (Text + Multimodal Vocals)",
    aiModeClaude: "Claude Cloud API",
    outputLanguageLabel: "Analysis Output Language",
    langEnOption: "English",
    langZhOption: "简体中文 (Simplified Chinese)",
    genreProfileLabel: "Genre Profile (Extensible Registry)",
    gridLabel: "grid",
    vocalLabel: "vocal",
    processing: "Processing…",
    startPipeline: "Start Analysis Pipeline",
    startHybridPipeline: "Start Hybrid Analysis",
    importRestore: "Import & Restore Session",
    selectFileFirst: "Please select an audio file, a MusicXML/MIDI score, or both first.",
    selectBundleFirst: "Please select a .mvibe.zip bundle file first.",
    invalidScoreFile: "Unsupported score format. Use .musicxml, .xml, .mxl, .mid, or .midi.",
    uploadFailed: "Upload failed",
    failedLoadProject: "Failed to load project",
    failedApplyOverrides: "Failed to apply overrides",
    failedAttachScore: "Failed to attach score",
    vocalAnalysisActive: "Vocal Analysis Active",
    sourceHybridBadge: "Hybrid",
    sourceAudioLabel: "Audio",
    sourceScoreLabel: "Score",
    attachScore: "Attach Score",
    replaceScore: "Replace Score",
    attachingScore: "Updating Score…",
    downloadBundle: "Download .mvibe.zip",
    playAudio: "Play audio",
    pauseAudio: "Pause audio",
    tabSheet: "Sheet Music & Harmony",
    tabEssay: "Theory & Vocal Essay",
    tabVideo: "4K Video Draft & Timeline",
    recognizedProgression: "Recognized Chord Progression",
    harmonicSequence: "Harmonic Sequence",
    scaleLabel: "Scale",
    detectedHighlights: "Detected Theory & Vocal Highlights",
    quickFixOverrides: "Quick-Fix Overrides (Skips Audio MIR)",
    keyTonic: "Key Tonic",
    mode: "Mode",
    globalBpm: "Global BPM",
    fixBarOpt: "Fix Bar (opt.)",
    noneOption: "None",
    newChord: "New Chord",
    newChordPlaceholder: "e.g. B7#11",
    rederiving: "Re-deriving…",
    applyRederive: "Apply & Re-derive",

    // SheetMusicViewer
    sheetFormatAria: "Sheet music format",
    printPdf: "PDF / Print",
    printPdfTitle: "Open print-ready view to save PDF",
    engravingScore: "Engraving vector score…",
    clickMeasureHint: "Click any measure to seek audio playback · Active:",
    engineLabel: "Engine",
    guitarDiagrams: "guitar chord diagrams",
    showBarTable: "Show bar-by-bar data table",
    hideBarTable: "Hide bar-by-bar data table",
    colBar: "Bar",
    colTime: "Time",
    colChord: "Chord",
    colRoman: "Roman",
    colWestern: "Western",
    colJianpu: "Jianpu",
    colGuitarTab: "Guitar TAB",
    strPrefix: "Str",
    fretPrefix: "Fret",

    // EssayReader
    vocalRange: "Vocal Range",
    tessitura: "Tessitura",
    intonationAccuracy: "Intonation Accuracy",
    avgVibrato: "Avg Vibrato",
    dynamicRange: "Dynamic Range",
    criticLabel: "Critic",
    depthAccessible: "Depth: Accessible",
    depthIntermediate: "Depth: Intermediate",
    depthAdvanced: "Depth: Conservatory / Advanced",
    aiAntigravityShort: "AI: Antigravity Plugin",
    aiGeminiShort: "AI: Gemini API",
    aiClaudeShort: "AI: Claude API",
    excerptsJianpu: "Excerpts: Jianpu (简谱)",
    excerptsWestern: "Excerpts: Western Staff",
    excerptsGuitarTab: "Excerpts: Guitar TAB",
    essayLangEn: "Essay: English",
    essayLangZh: "Essay: 简体中文",
    essayFocusPlaceholder:
      "Optional analytical focus (e.g., vocal belting & borrowed chords, or jazz guide tones)",
    generating: "Generating…",
    regenerateEssay: "Regenerate Essay",
    barCitationsVerified: "bar citations verified",
    verifiedLabel: "verified",
    flaggedLabel: "flagged",
    scoreExcerpts: "score excerpts",
    playExcerpt: "Play excerpt",
    essayWaiting: "Essay will appear once analysis completes.",
    unverifiedCitation: "Unverified bar citation",
    jumpTo: "Jump to",

    // VideoStudio
    exportResolution: "Export Resolution",
    res4k: "4K UHD (3840×2160 · Default)",
    res1080p: "1080p HD (Fast Laptop Export)",
    frameRate: "Frame Rate",
    fps30: "30 fps (Laptop Balanced)",
    fps60: "60 fps (Ultra Smooth)",
    visualTheme: "Visual Theme",
    themeWarm: "Warm Acoustic Studio",
    themeIvory: "Concert Ivory",
    themeMidnight: "Midnight Studio",
    videoLanguage: "Video HUD Language",
    autoPace: "Auto-Pace",
    autoPaceTitle: "Re-derive readability-paced scenes and callouts from analysis.json",
    saving: "Saving…",
    saveDraft: "Save Draft",
    rendering: "Rendering",
    approveAndRender: "Approve Draft & Render",
    progressionStrip: "Progression Strip",
    romanNumerals: "Roman Numerals",
    chordScales: "Chord-Scales",
    totalVideo: "Total Video",
    qaInsertsSuffix: "Q&A inserts",
    readabilityOk: "Readability OK",
    pacingNotes: "pacing notes",
    downloadMp4: "Download MP4",
    livePreviewTitle: "Live 4K Play-Through Preview",
    livePreviewDesc:
      "Vector-sharp browser preview of the exact Remotion composition—click any block on the timeline below to scrub.",
    timelineTitle: "Multi-Track Storyboard Timeline",
    timelineDesc:
      "Click any section, progression, callout, or Q&A insert to jump the 4K preview straight to that cue.",
    trackUnit: "track",
    trackSections: "Sections & Focus",
    trackProgressions: "Progressions",
    slidingWindowActive: "Sliding 4-chord phrase window active",
    trackCallouts: "Callouts",
    trackQaInserts: "Q&A Inserts",
    noQaInsertsYet: "No Pause-and-Compare inserts yet — add one in the Draft Q&A tab below",
    tabSceneCards: "Scene Cards",
    tabTimedCallouts: "Timed Callouts",
    tabDraftQa: "Draft Q&A A/B",
    developerJson: "Developer JSON",
    hideDeveloperJson: "Hide Developer JSON",
    dynamicFocusVisualizer: "Dynamic Focus Visualizer",
    sheetMusicView: "Sheet Music View",
    measureLabel: "Measure",
    categoryLabel: "Category",
    calloutTitleLabel: "Callout Title",
    calloutTitlePlaceholder: "e.g., Borrowed iv Color",
    conciseNoteLabel: "Concise Note (≤ 22 words / 44 chars)",
    conciseNotePlaceholder: "Minor iv adds bittersweet pull to I.",
    addNote: "Add Note",
    wordsUnit: "words",
    charsUnit: "chars",
    deleteCallout: "Delete callout",
    qaIntro1: "Ask why a specific chord works at any measure—Music Vibe synthesizes local",
    qaOriginalA: "Original (A)",
    qaAnd: "and",
    qaAlternativeB: "Alternative (B)",
    qaIntro2:
      "audio clips in the track's tempo and splices a Pause-and-Compare split screen into the 4K video.",
    measureAndChord: "Measure & Chord",
    compareVsChord: "Compare vs. Chord",
    compareVsPlaceholder: "e.g., F7 or Cm",
    yourQuestion: "Your Question",
    yourQuestionPlaceholder: "Why use this chord instead of the diatonic option?",
    synthesizing: "Synthesizing…",
    generateAb: "Generate A/B",
    pauseCompareAt: "Pause & Compare @ m.",
    previewInVideo: "Preview in Video",
    removeQaInsert: "Remove Q&A insert",
    hearA: "Hear A",
    stopA: "Stop A",
    hearB: "Hear B",
    stopB: "Stop B",
  },
  zh: {
    appSubtitle: "自动乐理与人声演唱分析工作室",
    laptopMode: "本地轻量模式",
    profilesCount: "种风格模板",
    connectingApi: "正在连接本地后端 API…",
    newOrImport: "新建 / 导入",
    dismiss: "关闭",
    studioSessions: "分析项目列表",
    emptySessionsPrefix: "上传音频文件或导入已保存的",
    emptySessionsSuffix: "缓存包即可开始。",
    stagesUnit: "个阶段",
    exportBundleTitle: "下载可移植的 .mvibe.zip 阶段缓存包",
    exportBundle: "导出 .mvibe.zip",
    portableCaches: "可移植阶段缓存",
    portableCachesDesc1: "可将任意项目打包为",
    portableCachesDesc2: "文件下载保存，后续重新导入即可继续编辑，无需重复运行音频 MIR 分析。",
    analyzeHeadline: "分析一首音乐作品",
    analyzeSubhead:
      "自动生成五线谱、简谱与吉他六线谱（TAB），产出带小节溯源的乐理与人声演唱深度文章，并构建 4K 同步演奏解析视频草稿——全流程轻量运行于本地笔记本。",
    uploadAudioTab: "上传音频 / 乐谱",
    importBundleTab: "导入 .mvibe.zip 缓存",
    chooseAudioFile: "选择音频文件（.wav、.mp3、.flac、.m4a）",
    chooseScoreFile: "选择 MusicXML / MIDI（.musicxml、.xml、.mxl、.mid）",
    chooseBundleFile: "选择已保存的缓存包（.mvibe.zip）",
    audioSlotTitle: "音频文件",
    scoreSlotTitle: "MusicXML / MIDI 乐谱",
    optionalWithScore: "有乐谱时可选",
    optionalWithAudio: "有音频时可选",
    selectedBadge: "已选择",
    uploadAudioHint: "用于同步播放试听、音轨分离与人声声学分析。",
    uploadScoreHint: "提供精确音符、拍号、和弦与多乐器声部（支持 MuScriptor、MuseScore、DAW 导出）。",
    importBundleHint: "即刻恢复已验证的乐理分析、文章、手动修正与 4K 视频草稿。",
    browseFile: "浏览文件",
    browseAudio: "选择音频",
    browseScore: "选择乐谱",
    replaceFile: "更换",
    clearFile: "移除",
    hybridModeTitle: "混合模式（音频 + 乐谱）",
    hybridModeDesc:
      "使用乐谱中的精确音符、拍号、和弦与复调声部，同时结合原曲音频提供同步播放与人声声学评估。",
    audioOnlyModeTitle: "音频 MIR 模式",
    audioOnlyModeDesc:
      "在本地串行运行音频 MIR 分析。可在上方同时附加 MusicXML / MIDI 乐谱以开启混合模式。",
    scoreOnlyModeTitle: "纯乐谱符号模式",
    scoreOnlyModeDesc:
      "直接基于乐谱进行精确记谱、和声与多轨分析。可在上方同时附加音频文件以启用同步播放与人声分析。",
    uploadAnyHint:
      "支持单独上传音频、单独上传 MusicXML/MIDI 乐谱，或同时上传两者（可直接将两个文件一起拖入）。",
    trackTitleLabel: "曲目标题（可选）",
    trackTitlePlaceholder: "例如：晴天、夜曲 或 Autumn Leaves",
    aiModeLabel: "AI 执行模式",
    aiModeAntigravity: "Antigravity 插件（本地 MCP — 无需 API Key）",
    aiModeGemini: "Gemini 云端 API（文本 + 多模态人声）",
    aiModeClaude: "Claude 云端 API",
    outputLanguageLabel: "分析结果输出语言",
    langEnOption: "English（英文）",
    langZhOption: "简体中文",
    genreProfileLabel: "音乐风格模板（可扩展注册表）",
    gridLabel: "网格",
    vocalLabel: "人声",
    processing: "处理中…",
    startPipeline: "开始分析流程",
    startHybridPipeline: "开始混合分析",
    importRestore: "导入并恢复项目",
    selectFileFirst: "请先选择音频文件、MusicXML/MIDI 乐谱，或同时选择两者。",
    selectBundleFirst: "请先选择一个 .mvibe.zip 缓存包文件。",
    invalidScoreFile: "不支持的乐谱格式。请使用 .musicxml、.xml、.mxl、.mid 或 .midi。",
    uploadFailed: "上传失败",
    failedLoadProject: "加载项目失败",
    failedApplyOverrides: "应用修正失败",
    failedAttachScore: "附加乐谱失败",
    vocalAnalysisActive: "已启用人声分析",
    sourceHybridBadge: "混合",
    sourceAudioLabel: "音频",
    sourceScoreLabel: "乐谱",
    attachScore: "附加乐谱",
    replaceScore: "更换乐谱",
    attachingScore: "更新乐谱中…",
    downloadBundle: "下载 .mvibe.zip",
    playAudio: "播放音频",
    pauseAudio: "暂停音频",
    tabSheet: "多格式乐谱与和声",
    tabEssay: "乐理与人声分析文章",
    tabVideo: "4K 视频草稿与时间轴",
    recognizedProgression: "识别和弦进行",
    harmonicSequence: "和声序列",
    scaleLabel: "推荐音阶",
    detectedHighlights: "已检测乐理与人声亮点",
    quickFixOverrides: "快速修正覆写（跳过音频 MIR 重算）",
    keyTonic: "主音 (Tonic)",
    mode: "调式 (Mode)",
    globalBpm: "全局 BPM",
    fixBarOpt: "修正小节（可选）",
    noneOption: "无",
    newChord: "新和弦记号",
    newChordPlaceholder: "例如：B7#11 或 Cm",
    rederiving: "重新推导中…",
    applyRederive: "应用并重新推导",

    // SheetMusicViewer
    sheetFormatAria: "乐谱格式切换",
    printPdf: "PDF / 打印",
    printPdfTitle: "打开打印预览页面以保存 PDF",
    engravingScore: "正在排版矢量乐谱…",
    clickMeasureHint: "点击任意小节即可跳转播放 · 当前小节：",
    engineLabel: "排版引擎",
    guitarDiagrams: "个吉他和弦指法图",
    showBarTable: "展开逐小节数据表",
    hideBarTable: "收起逐小节数据表",
    colBar: "小节",
    colTime: "时间",
    colChord: "和弦",
    colRoman: "级数",
    colWestern: "五线谱音名",
    colJianpu: "简谱",
    colGuitarTab: "吉他 TAB",
    strPrefix: "弦",
    fretPrefix: "品",

    // EssayReader
    vocalRange: "人声音域",
    tessitura: "核心音区",
    intonationAccuracy: "音准表现",
    avgVibrato: "平均颤音",
    dynamicRange: "动态范围",
    criticLabel: "评审引擎",
    depthAccessible: "深度：通俗易懂",
    depthIntermediate: "深度：进阶乐理",
    depthAdvanced: "深度：音乐学院专业",
    aiAntigravityShort: "AI：Antigravity 插件",
    aiGeminiShort: "AI：Gemini API",
    aiClaudeShort: "AI：Claude API",
    excerptsJianpu: "内嵌谱例：简谱",
    excerptsWestern: "内嵌谱例：五线谱",
    excerptsGuitarTab: "内嵌谱例：吉他六线谱",
    essayLangEn: "文章语言：English",
    essayLangZh: "文章语言：简体中文",
    essayFocusPlaceholder: "可选分析重点（例如：副歌高音混声与借用和弦，或爵士引导音声部）",
    generating: "生成中…",
    regenerateEssay: "重新生成文章",
    barCitationsVerified: "处小节引用已验证",
    verifiedLabel: "已验证",
    flaggedLabel: "待核对",
    scoreExcerpts: "段内嵌谱例",
    playExcerpt: "播放该谱例",
    essayWaiting: "分析完成后将自动展示乐理文章。",
    unverifiedCitation: "未验证的小节引用",
    jumpTo: "跳转至",

    // VideoStudio
    exportResolution: "导出分辨率",
    res4k: "4K 超清 (3840×2160 · 默认)",
    res1080p: "1080p 高清（笔记本快速导出）",
    frameRate: "帧率",
    fps30: "30 fps（均衡推荐）",
    fps60: "60 fps（超流畅）",
    visualTheme: "画面主题",
    themeWarm: "暖调声学工作室",
    themeIvory: "音乐厅象牙白",
    themeMidnight: "午夜暗色工作室",
    videoLanguage: "视频字幕语言",
    autoPace: "自动排版",
    autoPaceTitle: "根据 analysis.json 重新生成兼顾阅读节奏的场景与批注",
    saving: "保存中…",
    saveDraft: "保存草稿",
    rendering: "渲染中",
    approveAndRender: "确认草稿并渲染",
    progressionStrip: "和弦进行条",
    romanNumerals: "罗马数字级数",
    chordScales: "和弦音阶",
    totalVideo: "视频总时长",
    qaInsertsSuffix: "处问答对比插播",
    readabilityOk: "阅读节奏良好",
    pacingNotes: "条节奏提示",
    downloadMp4: "下载 MP4",
    livePreviewTitle: "4K 同步演奏实时预览",
    livePreviewDesc: "与 Remotion 最终渲染一致的矢量级浏览器预览——点击下方时间轴任意色块即可跳转。",
    timelineTitle: "多轨故事板时间轴",
    timelineDesc: "点击任意曲式段落、和弦进行、批注或问答插播，将 4K 预览直接定位到该时刻。",
    trackUnit: "全曲",
    trackSections: "段落与焦点",
    trackProgressions: "和弦进行",
    slidingWindowActive: "当前启用 4 和弦滑动乐句窗口",
    trackCallouts: "定时批注",
    trackQaInserts: "问答对比",
    noQaInsertsYet: "暂无暂停对比插播——可在下方「问答对比 A/B」标签页中创建",
    tabSceneCards: "场景卡片",
    tabTimedCallouts: "定时批注",
    tabDraftQa: "问答对比 A/B",
    developerJson: "开发者 JSON",
    hideDeveloperJson: "隐藏开发者 JSON",
    dynamicFocusVisualizer: "动态视觉焦点面板",
    sheetMusicView: "同步谱面视图",
    measureLabel: "小节",
    categoryLabel: "分类",
    calloutTitleLabel: "批注标题",
    calloutTitlePlaceholder: "例如：借用小下属 iv 色彩",
    conciseNoteLabel: "精简解说（≤ 44 汉字 / 22 英文词）",
    conciseNotePlaceholder: "小下属 iv 和弦为大调主和弦增添柔和忧伤的色彩。",
    addNote: "添加批注",
    wordsUnit: "词",
    charsUnit: "字",
    deleteCallout: "删除批注",
    qaIntro1: "针对任意小节提问「为什么用这个和弦？」——Music Vibe 将按原曲速度本地合成",
    qaOriginalA: "原版 (A)",
    qaAnd: "与",
    qaAlternativeB: "对比方案 (B)",
    qaIntro2: "音频片段，并在 4K 视频中无缝插入分屏暂停对比讲解。",
    measureAndChord: "小节与原和弦",
    compareVsChord: "对比替换和弦",
    compareVsPlaceholder: "例如：F7 或 Cm",
    yourQuestion: "你的乐理问题",
    yourQuestionPlaceholder: "为什么这里用这个和弦，而不是顺阶和弦？",
    synthesizing: "合成对比音频中…",
    generateAb: "生成 A/B 对比",
    pauseCompareAt: "暂停对比 @ 第",
    previewInVideo: "视频中预览",
    removeQaInsert: "移除该问答片段",
    hearA: "试听 A",
    stopA: "停止 A",
    hearB: "试听 B",
    stopB: "停止 B",
  },
} as const;

export type TranslationDict = (typeof TRANSLATIONS)["en"] | (typeof TRANSLATIONS)["zh"];

export function translateStage(stageId: string, lang: Language): string {
  const map: Record<Language, Record<string, string>> = {
    en: {
      mir: "Local MIR & Stems",
      theory: "Theory & Vocal",
      essay: "Grounded Essay",
      storyboard: "4K Video Draft",
    },
    zh: {
      mir: "本地 MIR 与分轨",
      theory: "乐理与人声分析",
      essay: "溯源乐理文章",
      storyboard: "4K 视频故事板",
    },
  };
  return map[lang][stageId] ?? stageId;
}

export function translateStatus(status: string, lang: Language): string {
  if (lang === "en") return status;
  const map: Record<string, string> = {
    created: "已创建",
    queued: "排队中",
    analyzing: "分析中",
    draft_ready: "草稿就绪",
    completed: "已完成",
    failed: "失败",
  };
  return map[status] ?? status;
}

export function translateGenreName(id: string, fallback: string, lang: Language): string {
  if (lang === "en") return fallback;
  const map: Record<string, string> = {
    modern_pop: "现代流行 (Modern Pop)",
    jazz: "爵士乐 (Jazz)",
    rnb_neosoul: "R&B / 新灵魂乐 (Neo-Soul)",
  };
  return map[id] ?? fallback;
}

export function translateGenreDesc(id: string, fallback: string, lang: Language): string {
  if (lang === "en") return fallback;
  const map: Record<string, string> = {
    modern_pop:
      "当代流行与人声音乐：主副歌结构、记忆点构建、和弦循环、调式借用、吉他/键盘伴奏与完整人声演唱表现分析。",
    jazz: "摇摆、波普、调式与现代爵士：ii–V–I 进行、三全音替代、延伸/变化和弦、和弦音阶映射、主题/独奏曲式与爵士人声律动。",
    rnb_neosoul:
      "当代 R&B 与新灵魂乐：丰满的 maj9/m9/13 延伸声部、福音色彩副属和弦与借用和弦、慵懒律动及富有表现力的人声转音花腔。",
  };
  return map[id] ?? fallback;
}

export function translateNotation(fmt: NotationFormat, lang: Language): string {
  const map: Record<Language, Record<NotationFormat, string>> = {
    en: {
      western: "Western Staff",
      jianpu: "Jianpu (简谱)",
      guitar_tab: "Guitar TAB",
      dual_western_jianpu: "Dual: Western + Jianpu",
      dual_western_tab: "Dual: Western + TAB",
    },
    zh: {
      western: "五线谱",
      jianpu: "简谱 (Jianpu)",
      guitar_tab: "吉他六线谱 (TAB)",
      dual_western_jianpu: "双谱：五线谱 + 简谱",
      dual_western_tab: "双谱：五线谱 + 吉他谱",
    },
  };
  return map[lang][fmt] ?? fmt;
}

export function translateVisualFocus(mode: VisualFocusMode, lang: Language): string {
  const map: Record<Language, Record<VisualFocusMode, string>> = {
    en: {
      melody_contour: "Melody Contour Ribbon",
      chord_voicing: "Chord Keyboard & Fretboard",
      rhythm_tempo: "Rhythm & Swing Wheel",
      vocal_performance: "Vocal Pitch, Vibrato & Dynamics",
      instrument_spotlight: "Instrument Spotlight",
    },
    zh: {
      melody_contour: "旋律音高走向图",
      chord_voicing: "和弦键盘与吉他指板",
      rhythm_tempo: "节奏律动与摇摆拍轮",
      vocal_performance: "人声音准、颤音与动态面板",
      instrument_spotlight: "乐器分轨聚焦面板",
    },
  };
  return map[lang][mode] ?? mode;
}

export function translateFindingType(type: string, lang: Language): string {
  if (lang === "en") return type.replaceAll("_", " ");
  const map: Record<string, string> = {
    recognized_progression: "典型和弦进行",
    modal_interchange: "同主音调式借用",
    borrowed_chord: "借用和弦",
    cadence: "终止式",
    secondary_dominant: "副属和弦",
    ii_v_i: "ii–V–I 进行",
    tritone_substitution: "三全音替代",
    backdoor_dominant: "后门属和弦",
    neosoul_voicing: "新灵魂乐声部",
    melodic_contour: "旋律走向与目标音",
    vocal_performance: "人声演唱亮点",
  };
  return map[type] ?? type.replaceAll("_", " ");
}

export function translateCalloutCategory(cat: string, lang: Language): string {
  if (lang === "en") return cat;
  const map: Record<string, string> = {
    harmony: "和声",
    melody: "旋律",
    rhythm: "节奏",
    vocal: "人声",
    instrument: "器乐",
    overview: "总览",
  };
  return map[cat] ?? cat;
}

interface LanguageContextValue {
  lang: Language;
  setLang: (lang: Language) => void;
  toggleLang: () => void;
  t: TranslationDict;
}

const LanguageContext = createContext<LanguageContextValue>({
  lang: "en",
  setLang: () => {},
  toggleLang: () => {},
  t: TRANSLATIONS.en,
});

const langListeners = new Set<() => void>();

function readClientLanguage(): Language {
  try {
    const saved = window.localStorage.getItem(STORAGE_KEY);
    if (saved === "zh" || saved === "en") return saved;
    if (navigator.language?.toLowerCase().startsWith("zh")) return "zh";
  } catch {
    // Ignore storage access failures
  }
  return "en";
}

function subscribeLanguage(onChange: () => void): () => void {
  langListeners.add(onChange);
  const handleStorage = (e: StorageEvent) => {
    if (e.key === STORAGE_KEY) onChange();
  };
  window.addEventListener("storage", handleStorage);
  return () => {
    langListeners.delete(onChange);
    window.removeEventListener("storage", handleStorage);
  };
}

export function LanguageProvider({ children }: { children: React.ReactNode }) {
  const lang = React.useSyncExternalStore<Language>(
    subscribeLanguage,
    readClientLanguage,
    () => "en"
  );

  useEffect(() => {
    try {
      document.documentElement.lang = lang === "zh" ? "zh-CN" : "en";
    } catch {
      // Ignore SSR
    }
  }, [lang]);

  const setLang = useCallback((next: Language) => {
    try {
      window.localStorage.setItem(STORAGE_KEY, next);
    } catch {
      // Ignore storage access failures
    }
    langListeners.forEach((listener) => listener());
  }, []);

  const toggleLang = useCallback(() => {
    setLang(lang === "en" ? "zh" : "en");
  }, [lang, setLang]);

  return (
    <LanguageContext.Provider value={{ lang, setLang, toggleLang, t: TRANSLATIONS[lang] }}>
      {children}
    </LanguageContext.Provider>
  );
}

export function useLanguage(): LanguageContextValue {
  return useContext(LanguageContext);
}

"use client";

import { useState, useEffect } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { 
  Activity, 
  Search, 
  RefreshCw, 
  SlidersHorizontal, 
  Trash2, 
  Download, 
  Globe, 
  ExternalLink,
  ChevronDown,
  ChevronUp,
  Heart,
  MessageSquare,
  Share2
} from "lucide-react";
import { Card, CardContent, CardDescription, CardHeader } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

const BACKEND_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

// ---------------------------------------------------------
// TypeScript Interfaces for Strict Type Safety
// ---------------------------------------------------------
interface Post {
  id: string;
  platform: string;
  post_id: string;
  handle: string;
  content: string;
  content_translated: Record<string, string>;
  language: string;
  category: string | null;
  sentiment: string;
  summary: string | null;
  region: string;
  engagement_score: number;
  likes: number;
  comments: number;
  shares: number;
  is_gibberish: boolean;
  url: string;
  published_at: string;
  fetched_at: string;
}

interface Cluster {
  id: string;
  label: string;
  post_count: number;
  created_at: string;
}

interface Pagination {
  total_items: number;
  page: number;
  limit: number;
  total_pages: number;
}

interface PostsResponse {
  posts: Post[];
  pagination: Pagination;
}

interface ScrapeStatusResponse {
  status: string;
  posts_scraped?: number;
  error?: string;
}

// Helper for relative time calculation (e.g. "2h ago")
function formatRelativeTime(dateString?: string): string {
  if (!dateString) return "unknown ago";
  try {
    const date = new Date(dateString);
    const now = new Date();
    const diffMs = now.getTime() - date.getTime();
    const diffMins = Math.floor(diffMs / 60000);
    const diffHours = Math.floor(diffMins / 60);
    const diffDays = Math.floor(diffHours / 24);

    if (diffMins < 1) return "just now";
    if (diffMins < 60) return `${diffMins}m ago`;
    if (diffHours < 24) return `${diffHours}h ago`;
    return `${diffDays}d ago`;
  } catch {
    return "recent ago";
  }
}

export default function Home() {
  const queryClient = useQueryClient();

  // ---------------------------------------------------------
  // 1. Dashboard State Variables
  // ---------------------------------------------------------
  const [platformFilters, setPlatformFilters] = useState<string[]>([]);
  const [selectedCategory, setSelectedCategory] = useState<string>("");
  const [selectedSentiment, setSelectedSentiment] = useState<string>("All");
  const [selectedLanguage, setSelectedLanguage] = useState<string>("");
  const [regionInput, setRegionInput] = useState<string>("");
  const [handleInput, setHandleInput] = useState<string>("");
  const [sortBy, setSortBy] = useState<string>("published_at");
  const [sortOrder, setSortOrder] = useState<string>("desc");
  const [searchInput, setSearchInput] = useState<string>("");
  const [debouncedSearch, setDebouncedSearch] = useState<string>("");
  const [viewMode, setViewMode] = useState<"all" | "clustered">("all");
  const [expandedCluster, setExpandedCluster] = useState<string | null>(null);
  const [currentPage, setCurrentPage] = useState<number>(1);
  const [activeTranslation, setActiveTranslation] = useState<Record<string, {lang: string, text: string}>>({});
  const [translatingPostId, setTranslatingPostId] = useState<string | null>(null);

  // Manual scrape job tracking states
  const [scrapeJobId, setScrapeJobId] = useState<string | null>(null);
  const [scrapeJobStatus, setScrapeJobStatus] = useState<string>("");

  // ---------------------------------------------------------
  // 2. Debouncing Keyword Search Input
  // ---------------------------------------------------------
  useEffect(() => {
    const handler = setTimeout(() => {
      setDebouncedSearch(searchInput);
      setCurrentPage(1); // Reset page on new search
    }, 300);
    return () => clearTimeout(handler);
  }, [searchInput]);

  // ---------------------------------------------------------
  // 3. Clear Filters Handler
  // ---------------------------------------------------------
  const handleClearFilters = () => {
    setPlatformFilters([]);
    setSelectedCategory("");
    setSelectedSentiment("All");
    setSelectedLanguage("");
    setRegionInput("");
    setHandleInput("");
    setSearchInput("");
    setDebouncedSearch("");
    setSortBy("published_at");
    setSortOrder("desc");
    setCurrentPage(1);
  };

  // ---------------------------------------------------------
  // 4. Data Querying Hooks via React Query
  // ---------------------------------------------------------

  // Query: Stats Aggregation Row
  const { data: statsData, isLoading: isStatsLoading } = useQuery({
    queryKey: ["stats"],
    queryFn: async () => {
      const response = await fetch(`${BACKEND_URL}/api/stats`);
      if (!response.ok) throw new Error("Failed to fetch dashboard statistics");
      return response.json();
    },
    refetchInterval: 60000 // Automatically refresh statistics card counters every 60s
  });

  // Query: Paginated Posts Feed
  const { data: postsData, isLoading: isPostsLoading } = useQuery<PostsResponse>({
    queryKey: [
      "posts",
      platformFilters,
      selectedCategory,
      selectedSentiment,
      selectedLanguage,
      regionInput,
      handleInput,
      sortBy,
      sortOrder,
      debouncedSearch,
      currentPage
    ],
    queryFn: async () => {
      const params = new URLSearchParams();
      params.append("page", currentPage.toString());
      params.append("limit", "10");
      params.append("sort_by", sortBy);
      params.append("sort_order", sortOrder);

      // Append active filters
      if (platformFilters.length > 0) {
        params.append("platform", platformFilters[0].toLowerCase());
      }
      if (selectedCategory) params.append("category", selectedCategory);
      if (selectedSentiment !== "All") params.append("sentiment", selectedSentiment.toLowerCase());
      if (selectedLanguage) params.append("language", selectedLanguage);
      if (regionInput) params.append("region", regionInput);
      if (handleInput) params.append("handle", handleInput);
      if (debouncedSearch) params.append("search", debouncedSearch);

      const response = await fetch(`${BACKEND_URL}/api/posts?${params.toString()}`);
      if (!response.ok) throw new Error("Failed to load posts data");
      return response.json();
    }
  });

  // Query: Clusters Accordion list
  const { data: clustersData, isLoading: isClustersLoading } = useQuery<Cluster[]>({
    queryKey: ["clusters"],
    queryFn: async () => {
      const response = await fetch(`${BACKEND_URL}/api/clusters`);
      if (!response.ok) throw new Error("Failed to load clusters");
      return response.json();
    },
    enabled: viewMode === "clustered" // Only query when looking at clustered view
  });

  // Query: Posts residing in specific topic cluster
  const { data: clusterPostsData, isLoading: isClusterPostsLoading } = useQuery<Post[]>({
    queryKey: ["cluster-posts", expandedCluster],
    queryFn: async () => {
      if (!expandedCluster) return [];
      const response = await fetch(`${BACKEND_URL}/api/posts?cluster_id=${expandedCluster}&limit=50`);
      if (!response.ok) throw new Error("Failed to load cluster posts");
      const data = await response.json();
      return data.posts || [];
    },
    enabled: !!expandedCluster // Only fetch when a cluster card is expanded
  });

  // ---------------------------------------------------------
  // 5. Scrape Job Triggering Mutation & Polling
  // ---------------------------------------------------------
  const scrapeMutation = useMutation({
    mutationFn: async () => {
      const response = await fetch(`${BACKEND_URL}/api/scrape`, { method: "POST" });
      if (!response.ok) throw new Error("Failed to queue background scrape job");
      return response.json();
    },
    onSuccess: (data) => {
      setScrapeJobId(data.job_id);
      setScrapeJobStatus("pending");
      console.log(`Manually triggered scraping. Created job ID: ${data.job_id}`);
    }
  });

  // Polling Hook checking Scraper Job progress
  useEffect(() => {
    if (!scrapeJobId) return;

    const intervalId = setInterval(async () => {
      try {
        const response = await fetch(`${BACKEND_URL}/api/scrape/status/${scrapeJobId}`);
        if (!response.ok) return;
        const job = (await response.json()) as ScrapeStatusResponse;
        
        setScrapeJobStatus(job.status);
        console.log(`Polling Scraper Job ${scrapeJobId} -> Status: ${job.status}`);

        if (job.status === "completed" || job.status === "failed") {
          clearInterval(intervalId);
          setScrapeJobId(null);
          
          // Invalidate cache queries to trigger instant dashboard updating
          queryClient.invalidateQueries({ queryKey: ["posts"] });
          queryClient.invalidateQueries({ queryKey: ["stats"] });
          queryClient.invalidateQueries({ queryKey: ["clusters"] });
        }
      } catch (e) {
        console.error("Job status polling exception:", e);
      }
    }, 2000); // Poll status every 2 seconds

    return () => clearInterval(intervalId);
  }, [scrapeJobId, queryClient]);

  // ---------------------------------------------------------
  // 6. Translation Triggering Handler
  // ---------------------------------------------------------
  const handleTranslatePost = async (postId: string, lang: string) => {
    setTranslatingPostId(postId);
    try {
      const response = await fetch(`${BACKEND_URL}/api/posts/${postId}/translate`);
      if (!response.ok) throw new Error("Translation request failed");
      const translations = (await response.json()) as Record<string, string>;
      
      const translatedText = translations[lang] || "Translation unavailable.";
      setActiveTranslation(prev => ({
        ...prev,
        [postId]: { lang, text: translatedText }
      }));
    } catch (e) {
      console.error(e);
      const errMessage = e instanceof Error ? e.message : "Failed";
      setActiveTranslation(prev => ({
        ...prev,
        [postId]: { lang, text: `Translation failed: ${errMessage}` }
      }));
    } finally {
      setTranslatingPostId(null);
    }
  };

  // ---------------------------------------------------------
  // 7. Dynamic Export Query String builder
  // ---------------------------------------------------------
  const getExportUrl = (format: "csv" | "pdf") => {
    const params = new URLSearchParams();
    params.append("format", format);
    if (platformFilters.length > 0) params.append("platform", platformFilters[0].toLowerCase());
    if (selectedCategory) params.append("category", selectedCategory);
    if (selectedSentiment !== "All") params.append("sentiment", selectedSentiment.toLowerCase());
    if (selectedLanguage) params.append("language", selectedLanguage);
    if (regionInput) params.append("region", regionInput);
    if (handleInput) params.append("handle", handleInput);
    if (debouncedSearch) params.append("search", debouncedSearch);
    params.append("sort_by", sortBy);
    params.append("sort_order", sortOrder);
    
    return `${BACKEND_URL}/api/export?${params.toString()}`;
  };

  // ---------------------------------------------------------
  // Helper calculations: Scraped relative minutes ago & sentiment H-bars
  // ---------------------------------------------------------
  const getMinutesSinceScrape = () => {
    if (!statsData?.last_scrape_time) return "N/A";
    try {
      const diffMs = new Date().getTime() - new Date(statsData.last_scrape_time).getTime();
      const mins = Math.floor(diffMs / 60000);
      return mins < 1 ? "Just now" : `${mins} mins ago`;
    } catch {
      return "Unknown";
    }
  };

  // Sentiment ratio calculations for small horizontal summary bar
  const getSentimentRatios = () => {
    const s = statsData?.sentiment_breakdown || {};
    const pos = s.positive || 0;
    const neg = s.negative || 0;
    const neu = s.neutral || 0;
    const total = pos + neg + neu;
    
    if (total === 0) return { positive: 33, negative: 33, neutral: 34 };
    return {
      positive: Math.round((pos / total) * 100),
      negative: Math.round((neg / total) * 100),
      neutral: Math.round((neu / total) * 100)
    };
  };

  const sentimentRatios = getSentimentRatios();

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 font-sans relative overflow-hidden pb-12">
      {/* 🚀 Sleek glowing visual background anchors */}
      <div className="absolute top-0 left-[-10%] w-[500px] h-[500px] rounded-full bg-violet-600/10 blur-[130px] pointer-events-none" />
      <div className="absolute bottom-0 right-[-10%] w-[600px] h-[600px] rounded-full bg-cyan-500/10 blur-[140px] pointer-events-none" />

      {/* Demo Mode Notification Banner */}
      {process.env.NEXT_PUBLIC_DEMO_MODE === "true" && (
        <div className="bg-gradient-to-r from-amber-600 to-amber-700 text-white text-center py-2 px-4 text-xs font-semibold tracking-wide shadow-md flex items-center justify-center gap-2 border-b border-amber-500/30 relative z-50">
          <span className="inline-block w-2 h-2 bg-white rounded-full animate-ping" />
          <span>Demo mode — showing sample data. Connect live APIs to fetch real posts.</span>
        </div>
      )}

      {/* =========================================================
          TOP NAVIGATION BAR
          ========================================================= */}
      <header className="border-b border-slate-800/60 bg-slate-950/80 backdrop-blur-md sticky top-0 z-50 transition-all">
        <div className="max-w-7xl mx-auto px-6 h-16 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="h-9 w-9 rounded-lg bg-gradient-to-tr from-violet-600 to-cyan-500 flex items-center justify-center shadow-lg shadow-violet-500/20">
              <Activity className="h-5 w-5 text-white animate-pulse" />
            </div>
            <span className="font-extrabold text-xl tracking-tight bg-gradient-to-r from-white via-slate-200 to-slate-400 bg-clip-text text-transparent">
              Zebvo Dashboard
            </span>
          </div>

          <div className="flex items-center gap-6">
            
            {/* Scrape Polling status banner */}
            {scrapeJobStatus && (
              <span className="hidden sm:inline-flex items-center gap-1.5 text-xs text-violet-400 animate-pulse bg-violet-950/20 px-2.5 py-1 rounded-full border border-violet-800/40">
                <span className="h-1.5 w-1.5 rounded-full bg-violet-400 animate-ping" />
                Scraper Run: <span className="font-bold uppercase">{scrapeJobStatus}</span>
              </span>
            )}

            {/* Scraped relative timer */}
            <div className="hidden md:flex items-center gap-2 text-xs text-slate-400 font-mono bg-slate-900/60 border border-slate-800/50 px-3 py-1 rounded-lg">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
              <span>Last scraped: {isStatsLoading ? "Loading..." : getMinutesSinceScrape()}</span>
            </div>

            {/* POST /api/scrape Action Button */}
            <Button
              onClick={() => scrapeMutation.mutate()}
              disabled={scrapeMutation.isPending || !!scrapeJobId}
              className="bg-violet-600 hover:bg-violet-500 text-white font-medium text-xs px-4 py-2 rounded-lg shadow-lg shadow-violet-500/10 flex items-center gap-2 transition-all active:scale-95 duration-200"
            >
              <RefreshCw className={scrapeMutation.isPending || scrapeJobId ? "h-3.5 w-3.5 animate-spin" : "h-3.5 w-3.5"} />
              Scrape Now
            </Button>
          </div>
        </div>
      </header>

      {/* =========================================================
          STATS CARDS ROW (4 CARDS)
          ========================================================= */}
      <section className="max-w-7xl w-full mx-auto px-6 mt-8">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-6">
          
          {/* Card 1: Total Posts */}
          <Card className="border-slate-900 bg-slate-900/20 backdrop-blur-md relative overflow-hidden group">
            <div className="absolute top-0 right-0 w-24 h-full bg-gradient-to-l from-violet-500/5 to-transparent pointer-events-none" />
            <CardHeader className="pb-1">
              <CardDescription className="text-2xs font-mono uppercase text-slate-500 group-hover:text-slate-400 transition-colors">
                Total Posts (24h)
              </CardDescription>
            </CardHeader>
            <CardContent>
              <div className="text-3xl font-extrabold tracking-tight text-white mt-1">
                {isStatsLoading ? "..." : statsData?.total_posts || 0}
              </div>
            </CardContent>
          </Card>

          {/* Card 2: Platforms Covered */}
          <Card className="border-slate-900 bg-slate-900/20 backdrop-blur-md relative overflow-hidden group">
            <CardHeader className="pb-1">
              <CardDescription className="text-2xs font-mono uppercase text-slate-500 group-hover:text-slate-400 transition-colors">
                Platforms Covered
              </CardDescription>
            </CardHeader>
            <CardContent>
              <div className="text-3xl font-extrabold tracking-tight text-white mt-1">
                {isStatsLoading ? "..." : Object.keys(statsData?.platform_breakdown || {}).length || 0}
              </div>
            </CardContent>
          </Card>

          {/* Card 3: Categories Found */}
          <Card className="border-slate-900 bg-slate-900/20 backdrop-blur-md relative overflow-hidden group">
            <CardHeader className="pb-1">
              <CardDescription className="text-2xs font-mono uppercase text-slate-500 group-hover:text-slate-400 transition-colors">
                Categories Found
              </CardDescription>
            </CardHeader>
            <CardContent>
              <div className="text-3xl font-extrabold tracking-tight text-white mt-1">
                {isStatsLoading ? "..." : Object.keys(statsData?.category_breakdown || {}).length || 0}
              </div>
            </CardContent>
          </Card>

          {/* Card 4: Sentiment Breakdown Horizontal Bar */}
          <Card className="border-slate-900 bg-slate-900/20 backdrop-blur-md relative overflow-hidden group">
            <CardHeader className="pb-1">
              <CardDescription className="text-2xs font-mono uppercase text-slate-500 group-hover:text-slate-400 transition-colors flex justify-between">
                <span>Sentiment Breakdown</span>
                {isStatsLoading ? null : (
                  <span className="text-slate-400 text-[10px]">
                    😊{sentimentRatios.positive}% | 😐{sentimentRatios.neutral}% | 😠{sentimentRatios.negative}%
                  </span>
                )}
              </CardDescription>
            </CardHeader>
            <CardContent className="pt-2.5">
              {isStatsLoading ? (
                <div className="h-4 bg-slate-800 animate-pulse rounded-full" />
              ) : (
                <div className="h-4 w-full rounded-full overflow-hidden flex bg-slate-800 border border-slate-950/20">
                  <div 
                    style={{ width: `${sentimentRatios.positive}%` }} 
                    className="bg-emerald-500 h-full transition-all duration-300" 
                    title={`Positive: ${sentimentRatios.positive}%`}
                  />
                  <div 
                    style={{ width: `${sentimentRatios.neutral}%` }} 
                    className="bg-slate-500 h-full transition-all duration-300" 
                    title={`Neutral: ${sentimentRatios.neutral}%`}
                  />
                  <div 
                    style={{ width: `${sentimentRatios.negative}%` }} 
                    className="bg-rose-500 h-full transition-all duration-300" 
                    title={`Negative: ${sentimentRatios.negative}%`}
                  />
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      </section>

      {/* =========================================================
          MAIN LAYOUT CONTAINER (SIDEBAR + CONTENT AREA)
          ========================================================= */}
      <div className="max-w-7xl w-full mx-auto px-6 mt-8 flex flex-col lg:flex-row gap-8 flex-grow">
        
        {/* =========================================================
            LEFT SIDEBAR FILTERS PANEL
            ========================================================= */}
        <aside className="w-full lg:w-64 flex-shrink-0 space-y-6">
          <div className="rounded-2xl border border-slate-800/60 bg-slate-900/10 p-6 backdrop-blur-md space-y-6">
            <div className="flex items-center justify-between pb-3 border-b border-slate-800/80">
              <h2 className="text-sm font-bold text-white flex items-center gap-2">
                <SlidersHorizontal className="h-4 w-4 text-violet-400" />
                Sidebar Filters
              </h2>
              <button 
                suppressHydrationWarning
                onClick={handleClearFilters}
                className="text-xs text-slate-500 hover:text-rose-400 font-medium transition-colors flex items-center gap-1"
              >
                <Trash2 className="h-3.5 w-3.5" />
                Clear
              </button>
            </div>

            {/* Platforms checkboxes (Exclusive single select mapping for simple Rest params) */}
            <div className="space-y-3">
              <label className="text-[10px] font-mono uppercase text-slate-500 tracking-wider">Scraped Platforms</label>
              <div className="grid grid-cols-2 lg:grid-cols-1 gap-2.5 pt-1">
                {["Twitter", "Reddit", "YouTube", "Instagram", "LinkedIn", "TikTok"].map(plat => (
                  <label key={plat} className="flex items-center gap-2.5 text-xs text-slate-400 hover:text-slate-200 cursor-pointer select-none transition-colors">
                    <input 
                      type="checkbox"
                      checked={platformFilters.includes(plat)}
                      onChange={(e) => {
                        if (e.target.checked) {
                          setPlatformFilters([plat]);
                        } else {
                          setPlatformFilters([]);
                        }
                        setCurrentPage(1);
                      }}
                      className="rounded border-slate-800 bg-slate-950 text-violet-600 focus:ring-violet-500 focus:ring-offset-slate-950 h-3.5 w-3.5 cursor-pointer" 
                    />
                    <span>{plat}</span>
                  </label>
                ))}
              </div>
            </div>

            {/* Category Dropdown */}
            <div className="space-y-2">
              <label className="text-[10px] font-mono uppercase text-slate-500 tracking-wider">Category</label>
              <select
                value={selectedCategory}
                onChange={(e) => {
                  setSelectedCategory(e.target.value);
                  setCurrentPage(1);
                }}
                className="w-full text-xs rounded-lg border border-slate-800 bg-slate-950 px-3 py-2.5 text-slate-300 focus:border-violet-500 focus:ring-1 focus:ring-violet-500 outline-none cursor-pointer transition-colors"
              >
                <option value="">All Categories</option>
                <option value="Application">Application</option>
                <option value="Renewal">Renewal</option>
                <option value="Appointments">Appointments</option>
                <option value="Tatkal">Tatkal</option>
                <option value="Visa">Visa</option>
                <option value="Travel Issues">Travel Issues</option>
                <option value="Government Announcements">Government Announcements</option>
                <option value="Scams/Fraud">Scams or Fraud</option>
                <option value="News">News</option>
                <option value="Personal Experiences">Personal Experiences</option>
              </select>
            </div>

            {/* Sentiment Radio Buttons */}
            <div className="space-y-2">
              <label className="text-[10px] font-mono uppercase text-slate-500 tracking-wider">Sentiment</label>
              <div className="space-y-2 pt-1">
                {["All", "Positive", "Neutral", "Negative"].map(s => (
                  <label key={s} className="flex items-center gap-2.5 text-xs text-slate-400 hover:text-slate-200 cursor-pointer select-none transition-colors">
                    <input 
                      type="radio" 
                      name="sentiment"
                      checked={selectedSentiment === s}
                      onChange={() => {
                        setSelectedSentiment(s);
                        setCurrentPage(1);
                      }}
                      className="text-violet-600 border-slate-800 bg-slate-950 focus:ring-violet-500 focus:ring-offset-slate-950 h-3.5 w-3.5 cursor-pointer"
                    />
                    <span>{s}</span>
                  </label>
                ))}
              </div>
            </div>

            {/* Language Dropdown */}
            <div className="space-y-2">
              <label className="text-[10px] font-mono uppercase text-slate-500 tracking-wider">Language</label>
              <select
                value={selectedLanguage}
                onChange={(e) => {
                  setSelectedLanguage(e.target.value);
                  setCurrentPage(1);
                }}
                className="w-full text-xs rounded-lg border border-slate-800 bg-slate-950 px-3 py-2.5 text-slate-300 focus:border-violet-500 focus:ring-1 focus:ring-violet-500 outline-none cursor-pointer transition-colors"
              >
                <option value="">All Languages</option>
                <option value="en">English (EN)</option>
                <option value="hi">Hindi (HI)</option>
                <option value="pa">Punjabi (PA)</option>
                <option value="es">Spanish (ES)</option>
                <option value="fr">French (FR)</option>
                <option value="de">German (DE)</option>
                <option value="ar">Arabic (AR)</option>
                <option value="zh">Chinese (ZH)</option>
                <option value="ru">Russian (RU)</option>
                <option value="ja">Japanese (JA)</option>
              </select>
            </div>

            {/* Region Text Input */}
            <div className="space-y-2">
              <label className="text-[10px] font-mono uppercase text-slate-500 tracking-wider">Region / Subreddit</label>
              <input 
                type="text" 
                placeholder="e.g. IndiaPassport"
                value={regionInput}
                onChange={(e) => {
                  setRegionInput(e.target.value);
                  setCurrentPage(1);
                }}
                className="w-full text-xs rounded-lg border border-slate-800 bg-slate-950 px-3 py-2.5 text-slate-300 placeholder-slate-600 focus:border-violet-500 focus:ring-1 focus:ring-violet-500 outline-none transition-colors"
              />
            </div>

            {/* Creator Handle Input */}
            <div className="space-y-2">
              <label className="text-[10px] font-mono uppercase text-slate-500 tracking-wider">Creator Handle</label>
              <input 
                type="text" 
                placeholder="e.g. passport_agent"
                value={handleInput}
                onChange={(e) => {
                  setHandleInput(e.target.value);
                  setCurrentPage(1);
                }}
                className="w-full text-xs rounded-lg border border-slate-800 bg-slate-950 px-3 py-2.5 text-slate-300 placeholder-slate-600 focus:border-violet-500 focus:ring-1 focus:ring-violet-500 outline-none transition-colors"
              />
            </div>

            {/* Sort by selector */}
            <div className="space-y-2 flex flex-col">
              <label className="text-[10px] font-mono uppercase text-slate-500 tracking-wider">Sort Content By</label>
              <select
                value={`${sortBy}:${sortOrder}`}
                onChange={(e) => {
                  const [col, order] = e.target.value.split(":");
                  setSortBy(col);
                  setSortOrder(order);
                  setCurrentPage(1);
                }}
                className="w-full text-xs rounded-lg border border-slate-800 bg-slate-950 px-3 py-2.5 text-slate-300 focus:border-violet-500 focus:ring-1 focus:ring-violet-500 outline-none cursor-pointer transition-colors"
              >
                <option value="published_at:desc">Latest Posts</option>
                <option value="published_at:asc">Oldest Posts</option>
                <option value="engagement_score:desc">Most Engaged (Views/All)</option>
                <option value="likes:desc">Most Liked</option>
              </select>
            </div>

          </div>
        </aside>

        {/* =========================================================
            MAIN CONTENT AREA
            ========================================================= */}
        <main className="flex-grow space-y-6 pb-24">
          
          {/* Keyword Search & View toggle Header */}
          <div className="flex flex-col md:flex-row gap-4 items-center justify-between rounded-2xl border border-slate-800/60 bg-slate-900/10 p-4 backdrop-blur-md">
            
            {/* Debounced Search Bar */}
            <div className="w-full md:max-w-md relative">
              <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-500" />
              <input 
                type="text" 
                placeholder="Search across original content & translations..."
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
                className="w-full text-xs pl-10 pr-4 py-2.5 rounded-lg border border-slate-800 bg-slate-950 text-slate-300 placeholder-slate-600 focus:border-violet-500 focus:ring-1 focus:ring-violet-500 outline-none transition-all duration-200"
              />
            </div>

            {/* View Mode Toggle: All Posts vs Clustered View */}
            <div className="flex rounded-lg bg-slate-950 p-1 border border-slate-800/80">
              <button
                suppressHydrationWarning
                onClick={() => {
                  setViewMode("all");
                  setExpandedCluster(null);
                }}
                className={`px-4 py-1.5 text-xs font-semibold rounded-md transition-all duration-200 ${
                  viewMode === "all" 
                    ? "bg-violet-600 text-white shadow-md shadow-violet-600/10" 
                    : "text-slate-400 hover:text-slate-200"
                }`}
              >
                All Posts
              </button>
              <button
                suppressHydrationWarning
                onClick={() => {
                  setViewMode("clustered");
                  setExpandedCluster(null);
                }}
                className={`px-4 py-1.5 text-xs font-semibold rounded-md transition-all duration-200 ${
                  viewMode === "clustered" 
                    ? "bg-violet-600 text-white shadow-md shadow-violet-600/10" 
                    : "text-slate-400 hover:text-slate-200"
                }`}
              >
                Clustered View
              </button>
            </div>
          </div>

          {/* =========================================================
              VIEW MODE: ALL POSTS VIEW
              ========================================================= */}
          {viewMode === "all" && (
            <div className="space-y-6">
              {isPostsLoading ? (
                // SKELETON LOADER GRID
                <div className="space-y-4">
                  {[1, 2, 3].map(i => (
                    <div key={i} className="h-44 rounded-2xl border border-slate-900 bg-slate-900/10 p-6 flex flex-col justify-between animate-pulse">
                      <div className="flex justify-between items-center">
                        <div className="flex items-center gap-3">
                          <div className="h-8 w-8 rounded-full bg-slate-800" />
                          <div className="space-y-1.5">
                            <div className="h-3 w-28 bg-slate-800 rounded" />
                            <div className="h-2 w-16 bg-slate-800 rounded" />
                          </div>
                        </div>
                        <div className="h-5 w-20 bg-slate-800 rounded" />
                      </div>
                      <div className="space-y-2 py-4">
                        <div className="h-3.5 w-full bg-slate-800 rounded" />
                        <div className="h-3.5 w-5/6 bg-slate-800 rounded" />
                      </div>
                      <div className="flex justify-between items-center pt-2">
                        <div className="h-4 w-32 bg-slate-800 rounded" />
                        <div className="h-8 w-24 bg-slate-800 rounded-lg" />
                      </div>
                    </div>
                  ))}
                </div>
              ) : !postsData?.posts || postsData.posts.length === 0 ? (
                // EMPTY STATE ILLUSTRATION
                <div className="rounded-2xl border border-slate-900 bg-slate-900/5 p-12 text-center flex flex-col items-center justify-center space-y-4">
                  <div className="h-16 w-16 rounded-full bg-slate-900 flex items-center justify-center border border-slate-800">
                    <SlidersHorizontal className="h-6 w-6 text-slate-600" />
                  </div>
                  <div className="space-y-1">
                    <h3 className="font-bold text-white text-base">No matching posts found</h3>
                    <p className="text-slate-500 text-xs max-w-sm mx-auto">
                      There are no crawled records matching your selected parameters. Try widening your search filters or clearing existing search keywords.
                    </p>
                  </div>
                  <Button onClick={handleClearFilters} variant="outline" className="border-slate-800 bg-slate-900/40 text-xs text-slate-300">
                    Reset Filter Query
                  </Button>
                </div>
              ) : (
                // POST CARDS FEED
                <div className="space-y-4">
                  {postsData.posts.map((post: Post) => {
                    const translated = activeTranslation[post.id];
                    return (
                      <Card key={post.id} className="border-slate-900 bg-slate-900/20 hover:border-slate-800/80 transition-all duration-200 relative overflow-hidden group">
                        
                        {/* Sentiment indicator colored block */}
                        <div className={`absolute left-0 top-0 w-1 h-full ${
                          post.sentiment === "positive" ? "bg-emerald-500" :
                          post.sentiment === "negative" ? "bg-rose-500" : "bg-slate-500"
                        }`} />
                        
                        <CardHeader className="flex flex-row items-center justify-between pb-3 pt-5 px-6">
                          <div className="flex items-center gap-3">
                            <div className="h-8 w-8 rounded-full bg-slate-950 flex items-center justify-center border border-slate-850 font-extrabold text-[10px] text-violet-400 tracking-wider">
                              {post.platform.substring(0,2).toUpperCase()}
                            </div>
                            <div>
                              <div className="flex items-center gap-2">
                                <span className="font-bold text-white text-xs hover:text-violet-400 transition-colors cursor-pointer">@{post.handle}</span>
                                <span className="text-[10px] text-slate-500">{post.region}</span>
                              </div>
                              <span className="text-[10px] text-slate-500 font-mono mt-0.5 block">{formatRelativeTime(post.published_at)}</span>
                            </div>
                          </div>

                          <div className="flex items-center gap-2">
                            {/* Sentiment emoji */}
                            <span className="text-sm" title={`Sentiment: ${post.sentiment}`}>
                              {post.sentiment === "positive" && "😊"}
                              {post.sentiment === "neutral" && "😐"}
                              {post.sentiment === "negative" && "😠"}
                            </span>
                            {/* Category badge */}
                            <Badge className={`text-3xs uppercase font-bold py-0.5 px-2 hover:opacity-90 ${
                              post.category === "Application" || post.category === "Tatkal" ? "bg-violet-950/40 text-violet-400 border border-violet-800/30" :
                              post.category === "Visa" || post.category === "Renewal" ? "bg-cyan-950/40 text-cyan-400 border border-cyan-800/30" :
                              post.category === "Scams/Fraud" ? "bg-rose-950/40 text-rose-400 border border-rose-800/30" :
                              "bg-slate-900 text-slate-400 border border-slate-800"
                            }`}>
                              {post.category || "Unclassified"}
                            </Badge>
                          </div>
                        </CardHeader>
                        
                        <CardContent className="px-6 pb-5 space-y-4">
                          
                          {/* Original content - limited height */}
                          <div className="text-xs text-slate-300 leading-relaxed font-sans line-clamp-3 overflow-hidden group-hover:text-slate-200 transition-colors whitespace-pre-line">
                            {post.content}
                          </div>

                          {/* AI generated summary badge display */}
                          {post.summary && (
                            <div className="p-3.5 rounded-lg bg-violet-950/10 border border-violet-900/20 space-y-1">
                              <span className="text-3xs font-bold text-violet-400 uppercase tracking-widest font-mono">AI generated summary:</span>
                              <p className="text-xs text-slate-300 leading-relaxed">{post.summary}</p>
                            </div>
                          )}

                          {/* Dynamic Translation Panel */}
                          {translated && (
                            <div className="p-3.5 rounded-lg bg-cyan-950/10 border border-cyan-900/20 space-y-1">
                              <span className="text-3xs font-bold text-cyan-400 uppercase tracking-widest font-mono">Translated ({translated.lang.toUpperCase()}):</span>
                              <p className="text-xs text-slate-300 leading-relaxed italic">{translated.text}</p>
                            </div>
                          )}

                          {/* Post Card Footer Actions */}
                          <div className="flex flex-col sm:flex-row gap-4 justify-between items-start sm:items-center pt-3 border-t border-slate-900/80">
                            
                            {/* Engagement indicators */}
                            <div className="flex items-center gap-4 text-slate-500 font-mono text-3xs">
                              <span className="flex items-center gap-1 hover:text-slate-300 transition-colors">
                                <Heart className="h-3.5 w-3.5 text-slate-500" />
                                {post.likes}
                              </span>
                              <span className="flex items-center gap-1 hover:text-slate-300 transition-colors">
                                <MessageSquare className="h-3.5 w-3.5 text-slate-500" />
                                {post.comments}
                              </span>
                              <span className="flex items-center gap-1 hover:text-slate-300 transition-colors">
                                <Share2 className="h-3.5 w-3.5 text-slate-500" />
                                {post.shares}
                              </span>
                              <span className="text-slate-600 bg-slate-900/50 px-2 py-0.5 rounded font-bold uppercase tracking-wider">
                                Score: {post.engagement_score}
                              </span>
                            </div>

                            {/* Dropdown translate action */}
                            <div className="flex items-center gap-3 w-full sm:w-auto justify-end">
                              
                              {/* External post link */}
                              {post.url && (
                                <a 
                                  href={post.url} 
                                  target="_blank" 
                                  rel="noopener noreferrer" 
                                  className="text-slate-500 hover:text-violet-400 p-1.5 hover:bg-slate-900 rounded-lg transition-all"
                                  title="Open Original Link"
                                >
                                  <ExternalLink className="h-3.5 w-3.5" />
                                </a>
                              )}

                              {/* Translate inline button selector */}
                              <div className="relative group/lang">
                                <Button
                                  disabled={translatingPostId === post.id}
                                  className="h-8 text-2xs bg-slate-900 hover:bg-slate-800 border border-slate-850 text-slate-300 gap-1.5 flex items-center"
                                >
                                  <Globe className="h-3 w-3 text-slate-400" />
                                  <span>{translatingPostId === post.id ? "Translating..." : "Translate"}</span>
                                  <ChevronDown className="h-3 w-3 text-slate-500" />
                                </Button>

                                {/* Dropdown menu languages (hidden by default, shown on hover/group) */}
                                <div className="absolute right-0 bottom-full mb-1 w-36 rounded-lg bg-slate-900 border border-slate-800 shadow-xl opacity-0 scale-95 pointer-events-none group-hover/lang:opacity-100 group-hover/lang:scale-100 group-hover/lang:pointer-events-auto transition-all duration-150 z-20 flex flex-col p-1">
                                  {[
                                    {c: "en", name: "English"},
                                    {c: "hi", name: "Hindi"},
                                    {c: "pa", name: "Punjabi"},
                                    {c: "es", name: "Spanish"},
                                    {c: "fr", name: "French"},
                                    {c: "de", name: "German"},
                                    {c: "ar", name: "Arabic"},
                                    {c: "zh", name: "Chinese"},
                                    {c: "ru", name: "Russian"},
                                    {c: "ja", name: "Japanese"}
                                  ].map(lang => (
                                    <button
                                      suppressHydrationWarning
                                      key={lang.c}
                                      onClick={() => handleTranslatePost(post.id, lang.c)}
                                      className="text-left text-3xs font-medium text-slate-400 hover:text-white hover:bg-slate-800 px-3 py-1.5 rounded transition-all"
                                    >
                                      {lang.name}
                                    </button>
                                  ))}
                                </div>
                              </div>

                            </div>
                          </div>

                        </CardContent>
                      </Card>
                    );
                  })}
                </div>
              )}

              {/* PAGINATION CONTROLS */}
              {postsData?.pagination && postsData.pagination.total_pages > 1 && (
                <div className="flex items-center justify-between border-t border-slate-800/60 pt-6">
                  <span className="text-3xs text-slate-500 font-mono">
                    Showing {(currentPage - 1) * 10 + 1} - {Math.min(currentPage * 10, postsData.pagination.total_items)} of {postsData.pagination.total_items} matches
                  </span>

                  <div className="flex items-center gap-2">
                    <Button
                      onClick={() => setCurrentPage(prev => Math.max(prev - 1, 1))}
                      disabled={currentPage === 1}
                      variant="outline"
                      className="border-slate-800 bg-slate-900/20 text-3xs px-3.5 py-1.5 text-slate-400 hover:text-white"
                    >
                      Prev
                    </Button>
                    <span className="text-2xs font-bold font-mono px-3.5 py-1 rounded bg-slate-900 border border-slate-800">
                      Page {currentPage} of {postsData.pagination.total_pages}
                    </span>
                    <Button
                      onClick={() => setCurrentPage(prev => Math.min(prev + 1, postsData.pagination.total_pages))}
                      disabled={currentPage === postsData.pagination.total_pages}
                      variant="outline"
                      className="border-slate-800 bg-slate-900/20 text-3xs px-3.5 py-1.5 text-slate-400 hover:text-white"
                    >
                      Next
                    </Button>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* =========================================================
              VIEW MODE: CLUSTERED ACCORDION VIEW
              ========================================================= */}
          {viewMode === "clustered" && (
            <div className="space-y-4">
              {isClustersLoading ? (
                // SKELETON CLUSTER BUILDER
                <div className="space-y-4 animate-pulse">
                  {[1, 2, 3].map(i => (
                    <div key={i} className="h-16 rounded-xl border border-slate-900 bg-slate-900/10 p-4" />
                  ))}
                </div>
              ) : !clustersData || clustersData.length === 0 ? (
                // EMPTY STATE CLUSTERS
                <div className="rounded-2xl border border-slate-900 bg-slate-900/5 p-12 text-center flex flex-col items-center justify-center space-y-4">
                  <div className="h-16 w-16 rounded-full bg-slate-900 flex items-center justify-center border border-slate-800">
                    <Globe className="h-6 w-6 text-slate-600 animate-spin" />
                  </div>
                  <div className="space-y-1">
                    <h3 className="font-bold text-white text-base">No Semantic Clusters Created Yet</h3>
                    <p className="text-slate-500 text-xs max-w-sm mx-auto">
                      FastAPI DBSCAN clustering builds groupings once you trigger a manual scraping job or have enough posts scraped. Click &quot;Scrape Now&quot; to generate.
                    </p>
                  </div>
                </div>
              ) : (
                // CLUSTER CARDS LIST
                <div className="space-y-3">
                  {clustersData.map((cluster: Cluster) => {
                    const isExpanded = expandedCluster === cluster.id;
                    return (
                      <div key={cluster.id} className="rounded-xl border border-slate-800/60 bg-slate-900/20 overflow-hidden transition-all duration-200">
                        
                        {/* Header trigger */}
                        <div 
                          onClick={() => setExpandedCluster(isExpanded ? null : cluster.id)}
                          className="p-4 flex items-center justify-between cursor-pointer hover:bg-slate-900/20 select-none transition-colors"
                        >
                          <div className="flex items-center gap-3">
                            <span className="text-base">🏷️</span>
                            <div>
                              <h3 className="text-xs font-extrabold text-white">{cluster.label}</h3>
                              <span className="text-[10px] text-slate-500 mt-0.5 block font-mono">Created {formatRelativeTime(cluster.created_at)}</span>
                            </div>
                          </div>

                          <div className="flex items-center gap-3">
                            <Badge className="bg-violet-950/40 text-violet-400 border border-violet-850 text-3xs font-semibold font-mono py-0.5 px-2.5">
                              {cluster.post_count} Posts
                            </Badge>
                            {isExpanded ? <ChevronUp className="h-4 w-4 text-slate-500" /> : <ChevronDown className="h-4 w-4 text-slate-500" />}
                          </div>
                        </div>

                        {/* Collapsible Posts grid container */}
                        {isExpanded && (
                          <div className="border-t border-slate-900/80 bg-slate-950/30 p-4 space-y-4">
                            {isClusterPostsLoading ? (
                              <div className="space-y-3 animate-pulse py-2">
                                <div className="h-10 bg-slate-900 rounded" />
                                <div className="h-10 bg-slate-900 rounded" />
                              </div>
                            ) : !clusterPostsData || clusterPostsData.length === 0 ? (
                              <p className="text-3xs text-slate-500 italic p-2">Empty cluster.</p>
                            ) : (
                              <div className="space-y-3">
                                {clusterPostsData.map((post: Post) => (
                                  <div key={post.id} className="p-3.5 rounded-lg border border-slate-800/60 bg-slate-950/80 space-y-2 hover:border-slate-700/60 transition-colors">
                                    <div className="flex items-center justify-between text-3xs font-mono text-slate-500">
                                      <span>@{post.handle} | {post.platform.toUpperCase()}</span>
                                      <span>{formatRelativeTime(post.published_at)}</span>
                                    </div>
                                    <p className="text-xs text-slate-300 leading-normal">{post.content}</p>
                                  </div>
                                ))}
                              </div>
                            )}
                          </div>
                        )}

                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          )}

          {/* =========================================================
              CONTENT AREA FOOTER - EXPORT BUTTONS
              ========================================================= */}
          <div className="rounded-2xl border border-slate-800/60 bg-slate-900/10 p-6 backdrop-blur-md flex flex-col sm:flex-row gap-4 items-center justify-between">
            <div className="space-y-1 text-center sm:text-left">
              <h4 className="text-xs font-extrabold text-white">Export Dataset</h4>
              <p className="text-[10px] text-slate-500 max-w-xs">
                Export matching crawled posts as standard formatting sheets respecting all active sidebar filter options.
              </p>
            </div>

            <div className="flex gap-3 w-full sm:w-auto justify-center">
              <a 
                href={getExportUrl("csv")}
                className="inline-flex items-center justify-center h-9 text-2xs font-semibold px-4 rounded-lg bg-slate-900 hover:bg-slate-800 border border-slate-850 text-slate-300 gap-1.5 transition-colors"
                download
              >
                <Download className="h-3.5 w-3.5 text-slate-400" />
                Export CSV
              </a>
              <a 
                href={getExportUrl("pdf")}
                className="inline-flex items-center justify-center h-9 text-2xs font-semibold px-4 rounded-lg bg-slate-900 hover:bg-slate-800 border border-slate-850 text-slate-300 gap-1.5 transition-colors"
                download
              >
                <Download className="h-3.5 w-3.5 text-slate-400" />
                Export PDF (ReportLab)
              </a>
            </div>
          </div>

        </main>
      </div>

    </div>
  );
}

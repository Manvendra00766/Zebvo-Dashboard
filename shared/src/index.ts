export interface User {
  id: string;
  email: string;
  name?: string;
  createdAt: string;
}

export interface SystemHealthStatus {
  status: 'healthy' | 'unhealthy' | 'degraded';
  version: string;
  uptimeSeconds: number;
  timestamp: string;
  services: {
    database: 'connected' | 'disconnected';
    redditApi: 'available' | 'unavailable';
    youtubeApi: 'available' | 'unavailable';
    geminiApi: 'available' | 'unavailable';
  };
}

export interface DashboardMetric {
  id: string;
  title: string;
  value: string | number;
  change: number; // e.g. 5.2 or -1.5
  trend: 'up' | 'down' | 'neutral';
  category: 'engagement' | 'audience' | 'system' | 'ai';
}

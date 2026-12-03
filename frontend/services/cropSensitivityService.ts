import { api } from "@/lib/api/client";

export interface SensitivityOverviewResponse {
  status: string;
  project: string;
  total_area_ha: number;
  total_gats: number;
  config: Record<string, any>;
  crops_evaluated: Array<{
    crop_code: string;
    crop_name: string;
    s1_mean_area_ha: number;
    s1_mean_pct: number;
    s2_mean_area_ha: number;
    s2_mean_pct: number;
    s3_mean_area_ha: number;
    s3_mean_pct: number;
    n_mean_area_ha: number;
    n_mean_pct: number;
    mean_baseline_retention_pct: number;
    pct_gats_above_90pct_stable: number;
    pct_gats_high_sensitivity: number;
  }>;
  crops_ranking: Array<{
    crop_code: string;
    crop_name: string;
    baseline_rank: number;
    simulated_mean_rank: number;
    simulated_std_rank: number;
    prob_rank_1_pct: number;
    prob_top_3_pct: number;
    stability_status: string;
  }>;
}

export interface OATRecord {
  crop_code: string;
  criterion: string;
  delta_pp?: number;
  delta_pct?: number;
  original_weight: number;
  modified_weight: number;
  weight_change_abs: number;
  s1_area_ha: number;
  s1_pct_area: number;
  s2_area_ha: number;
  s2_pct_area: number;
  s3_area_ha: number;
  s3_pct_area: number;
  n_area_ha: number;
  n_pct_area: number;
  changed_gats_count: number;
  pct_gats_changed: number;
  changed_area_ha: number;
  pct_area_affected: number;
  mean_score_delta: number;
  max_score_delta: number;
}

export interface CriterionRankingRecord {
  crop_code: string;
  crop_name: string;
  criterion: string;
  baseline_weight: number;
  spearman_rho: number;
  p_value: number;
  max_gats_flipped_oat: number;
  max_score_swing_oat: number;
  composite_sensitivity_index: number;
  rank_within_crop: number;
}

export interface ScenarioResult {
  scenario_id: string;
  name: string;
  description: string;
  weights: Record<string, number>;
  class_summary: {
    S1: { area_ha: number; pct_area: number; gat_count: number };
    S2: { area_ha: number; pct_area: number; gat_count: number };
    S3: { area_ha: number; pct_area: number; gat_count: number };
    N: { area_ha: number; pct_area: number; gat_count: number };
    total_area_ha: number;
    total_gats: number;
  };
  mean_score: number;
  score_std: number;
  mean_delta_score: number;
  max_delta_score: number;
  spearman_rho: number;
  transition: {
    total_gats: number;
    changed_gats: number;
    changed_pct_gats: number;
    changed_area_ha: number;
    counts: Record<string, Record<string, number>>;
    area_ha: Record<string, Record<string, number>>;
  };
}

export interface MultiScenarioResponse {
  status: string;
  crop_code: string;
  data: {
    crop_code: string;
    total_scenarios: number;
    baseline_summary: any;
    scenarios: ScenarioResult[];
  };
}

export interface MonteCarloRunResponse {
  status: string;
  crop_code: string;
  simulation_parameters: {
    num_simulations: number;
    uncertainty_cv: number;
    random_seed: number;
  };
  stability_summary: {
    mean_stability_index_ssi: number;
    robust_gats_count: number;
    robust_pct: number;
    moderate_gats_count: number;
    moderate_pct: number;
    vulnerable_gats_count: number;
    vulnerable_pct: number;
  };
  class_frequencies: {
    s1_mean_pct: number;
    s2_mean_pct: number;
    s3_mean_pct: number;
    n_mean_pct: number;
  };
  spearman_rank_correlations: Record<string, any>;
  sample_gats: any[];
}

export const cropSensitivityService = {
  async getOverview(): Promise<SensitivityOverviewResponse> {
    const res = await api.get("/crop-sensitivity/overview");
    return res.data;
  },

  async getOAT(cropCode: string, recalculate: boolean = false): Promise<{ crop_code: string; variations: OATRecord[] }> {
    const res = await api.get(`/crop-sensitivity/crops/${cropCode}/oat?recalculate=${recalculate}`);
    return res.data;
  },

  async getMultiScenarios(cropCode: string): Promise<MultiScenarioResponse> {
    const res = await api.get(`/crop-sensitivity/crops/${cropCode}/multi-scenarios`);
    return res.data;
  },

  async getRanking(cropCode: string): Promise<{ crop_code: string; criteria_rankings: CriterionRankingRecord[] }> {
    const res = await api.get(`/crop-sensitivity/crops/${cropCode}/ranking`);
    return res.data;
  },

  async getGatSensitivity(gatNo: string): Promise<any> {
    const res = await api.get(`/crop-sensitivity/gat/${gatNo}`);
    return res.data;
  },

  async runCustomSimulation(params: {
    cropCode: string;
    weights?: Record<string, number>;
    s1Cutoff?: number;
    s2Cutoff?: number;
    s3Cutoff?: number;
    irrigation?: boolean;
  }): Promise<any> {
    const res = await api.post(`/crop-sensitivity/simulate?crop_code=${params.cropCode}&s1_cutoff=${params.s1Cutoff ?? 80}&s2_cutoff=${params.s2Cutoff ?? 60}&s3_cutoff=${params.s3Cutoff ?? 40}&irrigation_available=${params.irrigation ?? true}`, params.weights || {});
    return res.data;
  },

  async runMonteCarlo(params: {
    cropCode: string;
    numSimulations?: number;
    uncertaintyCv?: number;
  }): Promise<MonteCarloRunResponse> {
    const res = await api.post(`/crop-sensitivity/crops/${params.cropCode}/monte-carlo-run?num_simulations=${params.numSimulations ?? 1000}&uncertainty_cv=${params.uncertaintyCv ?? 0.20}`);
    return res.data;
  },

  getSummaryCsvUrl(): string {
    return "/api/v1/crop-sensitivity/export/summary-csv";
  },

  getGeoJsonUrl(): string {
    return "/api/v1/crop-sensitivity/export/geojson";
  },

  getPdfUrl(): string {
    return "/api/v1/crop-sensitivity/export/pdf";
  }
};

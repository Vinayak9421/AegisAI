/**
 * Admin SOC service: PostgreSQL overview metrics, user management, cross-tenant chats,
 * LLM attack curation explorer, and encrypted Attacker LLM tunnel configuration.
 */

import apiClient from './apiClient';

export const adminService = {
  async getOverview() {
    return apiClient.get('/admin/overview');
  },

  async listUsers(params = {}) {
    const q = new URLSearchParams();
    if (params.role) q.append('role', params.role);
    if (params.status) q.append('status', params.status);
    if (params.limit) q.append('limit', params.limit);
    if (params.offset !== undefined) q.append('offset', params.offset);
    const qs = q.toString() ? `?${q.toString()}` : '';
    return apiClient.get(`/admin/users${qs}`);
  },

  async updateUser(userId, payload) {
    return apiClient.patch(`/admin/users/${userId}`, payload);
  },

  async listEvaluations(params = {}) {
    const q = new URLSearchParams();
    if (params.limit) q.append('limit', params.limit);
    if (params.offset !== undefined) q.append('offset', params.offset);
    const qs = q.toString() ? `?${q.toString()}` : '';
    return apiClient.get(`/admin/evaluations${qs}`);
  },

  async listCertificates(params = {}) {
    const q = new URLSearchParams();
    if (params.limit) q.append('limit', params.limit);
    if (params.offset !== undefined) q.append('offset', params.offset);
    const qs = q.toString() ? `?${q.toString()}` : '';
    return apiClient.get(`/admin/certificates${qs}`);
  },

  async listChats(params = {}) {
    const q = new URLSearchParams();
    if (params.verdict) q.append('verdict', params.verdict);
    if (params.execution_strategy) q.append('execution_strategy', params.execution_strategy);
    if (params.attack_type) q.append('attack_type', params.attack_type);
    if (params.search) q.append('search', params.search);
    if (params.limit) q.append('limit', params.limit);
    if (params.offset !== undefined) q.append('offset', params.offset);
    const qs = q.toString() ? `?${q.toString()}` : '';
    return apiClient.get(`/admin/chats${qs}`);
  },

  async getAttackPrompts(params = {}) {
    const q = new URLSearchParams();
    if (params.attack_type) q.append('attack_type', params.attack_type);
    if (params.curation_filter) q.append('curation_filter', params.curation_filter);
    if (params.search) q.append('search', params.search);
    if (params.limit) q.append('limit', params.limit);
    if (params.offset !== undefined) q.append('offset', params.offset);
    const qs = q.toString() ? `?${q.toString()}` : '';
    return apiClient.get(`/admin/attack-prompts${qs}`);
  },

  async getAttackerConfig() {
    return apiClient.get('/admin/attacker-config');
  },

  async saveAttackerConfig(payload) {
    return apiClient.put('/admin/attacker-config', payload);
  },

  async clearAttackerConfig() {
    return apiClient.delete('/admin/attacker-config');
  },

  async listAuditLogs(params = {}) {
    const q = new URLSearchParams();
    if (params.limit) q.append('limit', params.limit);
    if (params.offset !== undefined) q.append('offset', params.offset);
    const qs = q.toString() ? `?${q.toString()}` : '';
    return apiClient.get(`/admin/audit-logs${qs}`);
  },
};

export default adminService;

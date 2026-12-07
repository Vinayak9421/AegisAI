/**
 * Aegis AI - Centralized HTTP Client
 * Attaches JWT Bearer authentication, handles standard ApiResponse envelope,
 * and formats API errors.
 */

const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000/api/v1';

class ApiClient {
  constructor(baseUrl = API_BASE_URL) {
    this.baseUrl = baseUrl;
    this._refreshPromise = null;
  }

  getAuthToken() {
    return localStorage.getItem('aegis_token');
  }

  getRefreshToken() {
    return localStorage.getItem('aegis_refresh_token');
  }

  async _tryRefreshToken() {
    const refreshToken = this.getRefreshToken();
    if (!refreshToken) return null;
    if (!this._refreshPromise) {
      this._refreshPromise = (async () => {
        try {
          const resp = await fetch(`${this.baseUrl}/auth/refresh`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
            body: JSON.stringify({ refresh_token: refreshToken }),
          });
          if (!resp.ok) return null;
          const payload = await resp.json();
          const data = payload?.data || payload;
          if (data?.access_token) {
            localStorage.setItem('aegis_token', data.access_token);
            if (data.refresh_token) localStorage.setItem('aegis_refresh_token', data.refresh_token);
            if (data.user) localStorage.setItem('aegis_user', JSON.stringify(data.user));
            return data.access_token;
          }
          return null;
        } catch {
          return null;
        } finally {
          this._refreshPromise = null;
        }
      })();
    }
    return this._refreshPromise;
  }

  getTenantId() {
    const userJson = localStorage.getItem('aegis_user');
    if (!userJson) return null;
    try {
      const user = JSON.parse(userJson);
      return user.tenant_id;
    } catch {
      return null;
    }
  }

  async request(endpoint, options = {}, _retried = false) {
    const url = endpoint.startsWith('http') ? endpoint : `${this.baseUrl}${endpoint}`;
    const token = this.getAuthToken();
    const tenantId = this.getTenantId();

    const isFormData = options.body instanceof FormData;

    const headers = {
      ...(isFormData ? {} : { 'Content-Type': 'application/json' }),
      Accept: 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(tenantId ? { 'X-Tenant-ID': tenantId } : {}),
      ...options.headers,
    };

    const config = {
      ...options,
      headers,
    };

    try {
      const response = await fetch(url, config);

      if (
        response.status === 401 &&
        !_retried &&
        !endpoint.startsWith('/auth/login') &&
        !endpoint.startsWith('/auth/register') &&
        !endpoint.startsWith('/auth/refresh')
      ) {
        const refreshedToken = await this._tryRefreshToken();
        if (refreshedToken) {
          return this.request(endpoint, options, true);
        }
        // Refresh failed or absent -> clear session
        localStorage.removeItem('aegis_token');
        localStorage.removeItem('aegis_refresh_token');
        localStorage.removeItem('aegis_user');
        if (!window.location.pathname.startsWith('/login') && !window.location.pathname.startsWith('/register')) {
          window.dispatchEvent(new CustomEvent('aegis_auth_expired'));
        }
      }

      const isJson = response.headers.get('content-type')?.includes('application/json');
      const data = isJson ? await response.json() : await response.text();

      if (!response.ok) {
        const errorMsg = data?.error?.message || data?.detail || `Request failed with status ${response.status}`;
        throw new Error(errorMsg);
      }

      // Backend wraps data in { data: ..., meta: ... }
      return data?.data !== undefined ? data.data : data;
    } catch (err) {
      console.error(`API [${config.method || 'GET'}] ${url} failed:`, err);
      throw err;
    }
  }

  get(endpoint, headers = {}) {
    return this.request(endpoint, { method: 'GET', headers });
  }

  post(endpoint, body, headers = {}) {
    const isFormData = body instanceof FormData;
    return this.request(endpoint, {
      method: 'POST',
      body: isFormData ? body : JSON.stringify(body),
      headers,
    });
  }

  upload(endpoint, formData, headers = {}) {
    return this.request(endpoint, {
      method: 'POST',
      body: formData,
      headers,
    });
  }

  put(endpoint, body, headers = {}) {
    const isFormData = body instanceof FormData;
    return this.request(endpoint, {
      method: 'PUT',
      body: isFormData ? body : JSON.stringify(body),
      headers,
    });
  }

  patch(endpoint, body, headers = {}) {
    const isFormData = body instanceof FormData;
    return this.request(endpoint, {
      method: 'PATCH',
      body: isFormData ? body : JSON.stringify(body),
      headers,
    });
  }

  delete(endpoint, headers = {}) {
    return this.request(endpoint, { method: 'DELETE', headers });
  }
}

export const apiClient = new ApiClient();
export default apiClient;

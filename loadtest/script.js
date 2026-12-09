import http from 'k6/http';
import { check, sleep } from 'k6';

const BASE = __ENV.BASE_URL;
const N = parseInt(__ENV.VUS || '30');
const THINK = parseFloat(__ENV.THINK || '0.1');

export const options = {
  stages: [
    { duration: '3m', target: N }, // наростання
    { duration: '5m', target: N }, // стале навантаження
    { duration: '2m', target: 0 }, // спад
  ],
  thresholds: { http_req_failed: ['rate<0.05'] },
  summaryTrendStats: ['avg', 'med', 'p(95)', 'p(99)', 'max'],
};

const JSON_HEADERS = { headers: { 'Content-Type': 'application/json' } };
const rnd = () => 1 + Math.floor(Math.random() * 5); // початкові id 1..5

function get(path, name) {
  const res = http.get(`${BASE}${path}`, { tags: { name } });
  check(res, { [`${name} 200`]: (r) => r.status === 200 });
  return res;
}

export default function () {
  // 1 запис
  const uid = `${__VU}-${__ITER}-${Date.now()}`;
  const body = JSON.stringify({
    first_name: 'Load',
    last_name: 'Test',
    date_of_birth: '1999-01-01',
    email: `load-${uid}@example.com`,
  });
  const created = http.post(`${BASE}/customers`, body, {
    ...JSON_HEADERS,
    tags: { name: 'POST /customers' },
  });
  check(created, { 'create 201': (r) => r.status === 201 });
  const newId = created.status === 201 ? created.json('customer_id') : rnd();

  // 10 читань
  get('/customers?limit=20', 'GET /customers');
  get('/customers?limit=20', 'GET /customers');
  get(`/customers/${newId}`, 'GET /customers/{id}');
  get(`/customers/${newId}`, 'GET /customers/{id}');
  get(`/customers/${newId}/accounts`, 'GET /customers/{id}/accounts');
  get(`/customers/${rnd()}`, 'GET /customers/{id}');
  get(`/customers/${rnd()}/accounts`, 'GET /customers/{id}/accounts');
  get('/accounts?limit=20', 'GET /accounts');
  get(`/accounts/${rnd()}`, 'GET /accounts/{id}');
  get('/accounts?limit=20', 'GET /accounts');

  sleep(THINK);
}
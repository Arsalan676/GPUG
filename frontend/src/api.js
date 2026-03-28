import axios from 'axios'

const http = axios.create({ baseURL: '/api', timeout: 10000 })

export const getProviders     = ()        => http.get('/providers')
export const getJobs          = ()        => http.get('/jobs')
export const getJobBids       = (id)      => http.get(`/jobs/${id}/bids`)
export const createJob        = (payload) => http.post('/jobs', payload)
export const getAgentLogs     = ()        => http.get('/agent-logs')
export const getSchedule      = ()        => http.get('/schedule')
export const triggerVastaiSync = ()       => http.post('/vastai/sync')
export const getVastaiStatus  = ()        => http.get('/vastai/status')

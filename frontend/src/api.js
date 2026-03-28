import axios from 'axios'

const http = axios.create({ baseURL: '/api', timeout: 10000 })

export const getProviders = () => http.get('/providers')
export const getProvider  = (id) => http.get(`/providers/${id}`)
export const getJobs      = () => http.get('/jobs')
export const getJob       = (id) => http.get(`/jobs/${id}`)
export const getJobBid    = (id) => http.get(`/jobs/${id}/bids`)
export const createJob    = (payload) => http.post('/jobs', payload)

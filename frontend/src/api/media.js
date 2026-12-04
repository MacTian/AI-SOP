import http from './http'

export async function issueMediaTicket(scope, resource) {
  const { data } = await http.post('/api/auth/media-ticket', {
    scope,
    resource,
  })
  return data.ticket
}

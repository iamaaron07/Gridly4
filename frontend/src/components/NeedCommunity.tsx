import { Building2 } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Button, Card, EmptyState } from './ui/primitives'

export function NeedCommunity() {
  return (
    <Card>
      <EmptyState icon={<Building2 className="h-6 w-6" />} title="You're not part of a community yet"
        body="Create a community (you become its administrator) or ask a community administrator to add you by email."
        action={<Link to="/communities?create=1"><Button>Create a community</Button></Link>} />
    </Card>
  )
}

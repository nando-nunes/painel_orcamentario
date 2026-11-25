import { Etl } from '@/features/Etl'
import { Can } from '@/components/Can'

export default function Page() {
  return (
    <Can roles={['admin']}>
      <Etl />
    </Can>
  )
}

import { Organizacao } from '@/features/Organizacao'
import { Can } from '@/components/Can'

export default function Page() {
  return (
    <Can roles={['admin']}>
      <Organizacao />
    </Can>
  )
}

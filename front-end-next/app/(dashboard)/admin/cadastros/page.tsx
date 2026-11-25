import { Cadastros } from '@/features/Cadastros'
import { Can } from '@/components/Can'

export default function Page() {
  return (
    <Can roles={['admin']}>
      <Cadastros />
    </Can>
  )
}

import { Organizacao } from '@/feature_login/features/Organizacao'
import { Can } from '@/feature_login/components/Can'

export default function Page() {
  return (
    <Can roles={['admin']}>
      <Organizacao />
    </Can>
  )
}

import { useLocation, useNavigate } from 'react-router'
import EmployeeForm from './EmployeeForm'
import Page from './Page'

export default function AddEmployee() {
  const navigate = useNavigate()
  const { state } = useLocation()

  return (
    <Page title="Add employee">
      <EmployeeForm
        onSaved={({ id, name }) =>
          // Replaces the form, so that the browser's Back button does not return to it.
          navigate(`/employees/${id}`, {
            replace: true,
            state: { ...state, message: `${name} was added.` },
          })
        }
      />
    </Page>
  )
}

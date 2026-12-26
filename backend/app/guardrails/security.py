class EmployeeAccessDenied(PermissionError):
    """Raised when employee access lacks a matching authenticated identity."""


def authorize_employee_access(
    requested_employee_id: str,
    authenticated_employee_id: str | None,
) -> None:
    """Require a trusted authenticated identity matching the requested employee.

    The authenticated ID must come from server-verified authentication context,
    never from user text or an untrusted tool argument.
    """
    if (
        not isinstance(requested_employee_id, str)
        or not isinstance(authenticated_employee_id, str)
        or not requested_employee_id.strip()
        or not authenticated_employee_id.strip()
        or requested_employee_id.strip().casefold()
        != authenticated_employee_id.strip().casefold()
    ):
        raise EmployeeAccessDenied("Employee record access is not authorized.")

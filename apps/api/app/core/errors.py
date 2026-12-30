from fastapi import HTTPException


def not_found(what: str = "Resource") -> HTTPException:
    # Deliberately generic: no existence oracle across tenants/customers.
    return HTTPException(404, f"{what} not found")


def forbidden(msg: str = "Forbidden") -> HTTPException:
    return HTTPException(403, msg)

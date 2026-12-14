from fastapi import FastAPI, HTTPException

app = FastAPI(
    title="Interview IQ API",
    description="Backend API for Interview IQ",
    version="1.0.0",
)

applicants = [
    {"id": 1, "name": "Aditya Mondal", "email": "aditya@example.com", "duration": 10},
    {"id": 2, "name": "Rahul Das", "email": "rahul@example.com", "duration": 20},
]


@app.get("/")
def root():
    return {"success": True, "message": "Welcome to Interview IQ API"}


@app.get("/health")
def health_check():
    return {
        "success": True,
        "status": "healthy",
        "service": "interview-iq-backend",
        "version": "1.0.0",
    }


# @app.get("/applicants")
# def get_all_applicants():
#     return {
#         "success": True,
#         "message": "Applicants fetched successfully",
#         "data": applicants,
#     }


# @app.get("/applicants/{applicant_id}")
# def get_applicant_byId(applicant_id: int):

#     for applicant in applicants:
#         if applicant["id"] == applicant_id:
#             return {"success": True, "data": applicant}

#     raise HTTPException(status_code=404, detail="Applicant not found")


@app.get("/applicants")
def get_all_applicants_by_duration(duration: int | None = None):

    result = applicants

    if duration is not None:
        result = [
            applicant for applicant in applicants if applicant["duration"] == duration
        ]
    return {"success": True, "total": len(result), "data": result}

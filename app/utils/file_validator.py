from fastapi import HTTPException, UploadFile

MAX_FILE_SIZE = 5 * 1024 * 1024


async def validate_resume(resume: UploadFile):

    if resume.content_type != "application/pdf":
        raise HTTPException(status_code=400, detail="Only PDF files are allowed")

    file_content = await resume.read(MAX_FILE_SIZE + 1)

    if len(file_content) > MAX_FILE_SIZE:
        raise HTTPException(status_code=413, detail="File size must not exceed 5 MB")

    if not file_content.startswith(b"%PDF-"):
        raise HTTPException(status_code=400, detail="Invalid PDF file")

    await resume.seek(0)

    return {
        "filename": resume.filename,
        "content_type": resume.content_type,
        "size": len(file_content),
    }

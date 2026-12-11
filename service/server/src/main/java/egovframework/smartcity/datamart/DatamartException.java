package egovframework.smartcity.datamart;

public final class DatamartException extends RuntimeException {
    private final int status;
    private final String code;
    public DatamartException(int status, String code, String message) {
        super(message); this.status = status; this.code = code;
    }
    public int getStatus() { return status; }
    public String getCode() { return code; }
}

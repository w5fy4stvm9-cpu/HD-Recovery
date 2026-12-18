`panic-full-ios11.ips` is a real .ips report (bug_type 210) with two device-unique values
replaced: `incident_id`/`incident` and `crashReporterKey`. Nothing else in the file was
edited: the product, the build, the kernel string, the panic text, the stackshot and the
binary images are as the phone wrote them. It is committed because `test_panicread.py`
reads it: without it the reader's real-file path had no test, and the file was excluded by
the repository's `*.ips` ignore rule, so a clean clone errored on seven tests.

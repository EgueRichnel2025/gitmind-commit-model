# Analyse qualitative — pilote GitMind 500 étapes

## Périmètre et méthode

- Rapport évalué : artifacts/evaluation/comparison_pilot500_50.json
- Échantillon évalué : 50 exemples du split validation.
- Exemples examinés : 20.
- Sélection : 5 exemples par strate, selon le delta de Token F1 candidat − baseline.
- Les données du split test ne sont pas ouvertes par ce script.
- L'entrée affichée est reconstruite en décodant input_ids du Parquet. Elle correspond à l'entrée chunkée/tronquée réellement fournie au modèle, pas nécessairement au diff Git complet.

Les exemples sont des cas d'analyse, pas une évaluation humaine en aveugle. Les commentaires sur leur pertinence doivent être ajoutés après lecture.

## Forte amélioration du Token F1

### Validation #1316575 — marquezproject/marquez — src/test/java/marquez/client/utils/JsonUtilsTest.java

- Langage : Java | Changement : ADD | Licence : Apache License 2.0
- Commit : 6013ea6b58cbd8269e085eff1628284ec531fa46
- Chunk : 3/3 | Source : 256 tokens | Cible : 6 tokens
- Token F1 : baseline 0.0000 → candidat 0.4444 (Δ +0.4444)
- ROUGE-L : baseline 0.0000 → candidat 0.5000 (Δ +0.5000)
- Référence Parquet identique au rapport : True

**Entrée réellement fournie au modèle**

~~~~text
File: src/test/java/marquez/client/utils/JsonUtilsTest.java
Change type: ADD
Diff:
() {
+ assertThatNullPointerException().isThrownBy(() -> JsonUtils.toJson(null));
+ }
+
+ @Test
+ public void testFromJson() {
+ final Object actual = JsonUtils.fromJson(JSON, new TypeReference<Object>() {});
+ assertThat(actual).isEqualToComparingFieldByField(OBJECT);
+ }
+
+ @Test
+ public void testFromJson_throwsOnNull() {
+ assertThatNullPointerException().isThrownBy(() -> JsonUtils.fromJson(JSON, null));
+
+ assertThatNullPointerException()
+ .isThrownBy(() -> JsonUtils.fromJson(null, new TypeReference<Object>() {}));
+ }
+
+ @JsonAutoDetect(fieldVisibility = Visibility.ANY)
+ static final class Object {
+ String value;
+
+ @JsonCreator
+ Object(final String value) {
+ this.value = value;
+ }
+ }
+}
~~~~

**Message attendu**

~~~~text
Add JsonUtilsTest
~~~~

**CodeT5 original**

~~~~text
public void testFromJson_throwsOnNull() {
+{
+ this.value = null;
+{
+ this.value = null;
+this.value = null;
+{
+ this.value = null;
+{
+ this.value = null;
+this.value = null;
+this.value = null;
+this.value = null;
+
~~~~

**GitMind pilote**

~~~~text
Add a bug in JsonUtilsTest.java
~~~~

---

### Validation #3248904 — syndesisio/syndesis — connectors/aws-s3-copy-object-connector/src/test/java/io/syndesis/s3/copy/AmazonS3ClientMock.java

- Langage : Java | Changement : ADD | Licence : Apache License 2.0
- Commit : b7b01975505e6e13f46187a821a94142961698f2
- Chunk : 15/25 | Source : 512 tokens | Cible : 11 tokens
- Token F1 : baseline 0.0000 → candidat 0.3077 (Δ +0.3077)
- ROUGE-L : baseline 0.0000 → candidat 0.3077 (Δ +0.3077)
- Référence Parquet identique au rapport : True

**Entrée réellement fournie au modèle**

~~~~text
File: connectors/aws-s3-copy-object-connector/src/test/java/io/syndesis/s3/copy/AmazonS3ClientMock.java
Change type: ADD
Diff:
 public AccessControlList getObjectAcl(String bucketName, String key) throws AmazonClientException, AmazonServiceException {
+ throw new UnsupportedOperationException();
+ }
+
+ @Override
+ public AccessControlList getObjectAcl(String bucketName, String key, String versionId) throws AmazonClientException, AmazonServiceException {
+ throw new UnsupportedOperationException();
+ }
+
+ @Override
+ public void setObjectAcl(String bucketName, String key, AccessControlList acl) throws AmazonClientException, AmazonServiceException {
+ throw new UnsupportedOperationException();
+ }
+
+ @Override
+ public void setObjectAcl(String bucketName, String key, CannedAccessControlList acl) throws AmazonClientException, AmazonServiceException {
+ throw new UnsupportedOperationException();
+ }
+
+ @Override
+ public void setObjectAcl(String bucketName, String key, String versionId, AccessControlList acl) throws AmazonClientException, AmazonServiceException {
+ throw new UnsupportedOperationException();
+ }
+
+ @Override
+ public void setObjectAcl(String bucketName, String key, String versionId, CannedAccessControlList acl) throws AmazonClientException, AmazonServiceException {
+ throw new UnsupportedOperationException();
+ }
+
+ @Override
+ public AccessControlList getBucketAcl(String bucketName) throws AmazonClientException, AmazonServiceException {
+ throw new UnsupportedOperationException();
+ }
+
+ @Override
+ public void setBucketAcl(String bucketName, AccessControlList acl) throws AmazonClientException, AmazonServiceException {
+ throw new UnsupportedOperationException();
+ }
+
+ @Override
+ public void setBucketAcl(String bucketName, CannedAccessControlList acl) throws AmazonClientException, AmazonServiceException {
+ throw new UnsupportedOperationException();
+ }
+
+ @Override
+ public ObjectMetadata getObjectMetadata(String bucketName, String key) throws AmazonClientException, AmazonServiceException {
+ throw new UnsupportedOperationException();
+ }
+
+ @Override
+ public ObjectMetadata getObjectMetadata(GetObjectMetadataRequest getObjectMetadataRequest) throws AmazonClientException, AmazonServiceException {
+ throw new UnsupportedOperationException();
+ }
+
+
+ @Override
+ public S3Object getObject(String bucketName, String key) throws AmazonClientException, AmazonServiceException {
+ for (S3Object s3Object : objects) {
+ if
~~~~

**Message attendu**

~~~~text
Resolves Create an AWS S3 Copy Object Connector
~~~~

**CodeT5 original**

~~~~text
throws AmazonClientException, AmazonServiceException {throw new UnsupportedOperationException();
+ }
+new UnsupportedOperationException();
+ }
+new UnsupportedOperationException();
+ }
+new UnsupportedOperationException();
+ }
+new UnsupportedOperationException();
+ }
+new UnsupportedOperationException();
+ }
+new UnsupportedOperationException();
+ }
+new UnsupportedOperationException();
+ }
+new UnsupportedOperationException();
+ }
+new UnsupportedOperationException();
+ }

~~~~

**GitMind pilote**

~~~~text
Create a copy of AmazonS3ClientMock
~~~~

---

### Validation #1982788 — polyaxon/traceml — tests/test_versions/test_views.py

- Langage : Python | Changement : MODIFY | Licence : Apache License 2.0
- Commit : 200b2bc1c9423953544a6f6b07c15cafcc060dd4
- Chunk : 7/7 | Source : 119 tokens | Cible : 7 tokens
- Token F1 : baseline 0.0000 → candidat 0.2857 (Δ +0.2857)
- ROUGE-L : baseline 0.0000 → candidat 0.4000 (Δ +0.4000)
- Référence Parquet identique au rapport : True

**Entrée réellement fournie au modèle**

~~~~text
File: tests/test_versions/test_views.py
Change type: MODIFY
Diff:
@@ -3,7 +3,7 @@ from rest_framework import status
from polyaxon.urls import API_V1
from polyaxon.utils import config
from tests.utils import BaseViewTest
-from versions.models import ChartVersion, CliVersion, LibVersion, PlatformVersion
+from models.versions import ChartVersion, CliVersion, LibVersion, PlatformVersion
class TestVersionViewsV1(BaseViewTest):
~~~~

**Message attendu**

~~~~text
Move versions models and admin
~~~~

**CodeT5 original**

~~~~text
::::::::::::::::::::::::::
~~~~

**GitMind pilote**

~~~~text
Update versions.models.versions.py and versions.models.versions.py
~~~~

---

### Validation #541909 — htmlcoin/htmlcoin — src/rpc/rawtransaction.cpp

- Langage : C++ | Changement : MODIFY | Licence : MIT License
- Commit : 321cc0e9bd7aa6eb8f51ba9a97bbd9ddf4b91ead
- Chunk : 3/4 | Source : 512 tokens | Cible : 11 tokens
- Token F1 : baseline 0.0000 → candidat 0.2500 (Δ +0.2500)
- ROUGE-L : baseline 0.0000 → candidat 0.3077 (Δ +0.3077)
- Référence Parquet identique au rapport : True

**Entrée réellement fournie au modèle**

~~~~text
File: src/rpc/rawtransaction.cpp
Change type: MODIFY
Diff:
VM::GetEVMDefault().toRaw()) << CScriptNum(nGasLimit) << CScriptNum(nGasPrice) << ParseHex(bytecodehex) <<OP_CREATE;
+ }
+ else
+ {
+ // Get the contract address
+ if(!Contract.exists("contractAddress") || !Contract["contractAddress"].isStr())
+ throw JSONRPCError(RPC_INVALID_PARAMETER, std::string("Invalid parameter, contract address is mandatory."));
+
+ std::string contractaddress = Contract["contractAddress"].get_str();
+ if(contractaddress.size() != 40 || !CheckHex(contractaddress))
+ throw JSONRPCError(RPC_INVALID_ADDRESS_OR_KEY, "Incorrect contract address");
+
+ dev::Address addrAccount(contractaddress);
+ if(!globalState->addressInUse(addrAccount))
+ throw JSONRPCError(RPC_INVALID_ADDRESS_OR_KEY, "contract address does not exist");
+
+ // Get the contract data
+ if(!Contract.exists("data") || !Contract["data"].isStr())
+ throw JSONRPCError(RPC_INVALID_PARAMETER, std::string("Invalid parameter, contract data is mandatory."));
+
+ std::string datahex = Contract["data"].get_str();
+ if(datahex.size() % 2 != 0 || !CheckHex(datahex))
+ throw JSONRPCError(RPC_TYPE_ERROR, "Invalid data (data not hex)");
+
+ // Get amount
+ if (Contract.exists("amount")){
+ nAmount = AmountFromValue(Contract["amount"]);
+ if (nAmount < 0)
+ throw JSONRPCError(RPC_TYPE_ERROR, "Invalid amount for call contract");
+ }
+
// Add call contract output
- CScript scriptPubKey = CScript() << CScriptNum(VersionVM::GetEVMDefault().toRaw()) << CScriptNum(nGasLimit) << CScriptNum(nGasPrice) << ParseHex(datahex) << ParseHex(contractaddress) << OP_CALL;
+ scriptPubKey = CScript() << CScriptNum(VersionVM::Get
~~~~

**Message attendu**

~~~~text
Add create contract option in createrawtransaction
~~~~

**CodeT5 original**

~~~~text
CScript() << CScriptNum(VersionVM::GetEVMDefault().toRaw()) << CScriptNum(nGasLimit)<< CScriptNum(nGasPrice) << ParseHex(bytecodehex)CScript(VersionVM::GetEVMDefault().toRaw()) << CScriptNum(nGasLimit) <<CScriptNum(nGasPrice) << ParseHex(bytecodehex) <<<< CScriptNum(nGas
~~~~

**GitMind pilote**

~~~~text
[src] Add call contract to rawtransaction.cpp
~~~~

---

### Validation #743398 — aws/aws-toolkit-jetbrains — resources/resources/software/aws/toolkits/resources/MessagesBundle.properties

- Langage : Kotlin | Changement : MODIFY | Licence : Apache License 2.0
- Commit : 779448ae94d625489c6072c8f3469f25abddd273
- Chunk : 1/1 | Source : 211 tokens | Cible : 13 tokens
- Token F1 : baseline 0.0923 → candidat 0.3333 (Δ +0.2410)
- ROUGE-L : baseline 0.0909 → candidat 0.2353 (Δ +0.1444)
- Référence Parquet identique au rapport : True

**Entrée réellement fournie au modèle**

~~~~text
File: resources/resources/software/aws/toolkits/resources/MessagesBundle.properties
Change type: MODIFY
Diff:
@@ -171,7 +171,7 @@ caws.configure_workspace_title=Configure Dev Environment: {0} in {1}
caws.connected.builder_id=\ AWS Builder ID Connected
caws.connecting.checking=Checking state of Dev Environment
caws.connecting.in_progress=Connecting to Dev Environment: {0}
-caws.connecting.waiting_for_environment=Waiting for Dev Environment to be ready
+caws.connecting.waiting_for_environment=Launching Dev Environment (This may take a few minutes)
caws.connection_progress_panel_title=Amazon CodeCatalyst Dev Environment: {0}
caws.copy.url.select_repository=Select a repository to clone
caws.create_workspace=Create Dev Environment
~~~~

**Message attendu**

~~~~text
Provided a message: launching dev environment takes few minutes
~~~~

**CodeT5 original**

~~~~text
{0}
caws.connection_progress_panel_title=Amazon CodeCatalyst Dev Environment:{0}
caws.connection_progress_panel_title=Amazon CodeCatalyst Dev Environment: {0}{0}
caws.connecting.waiting_for_environment=Waiting for Dev Environment toto be ready
caws.connecting.waiting_for_environment=Waiting for Dev Environmentto be ready
~~~~

**GitMind pilote**

~~~~text
Create Dev Environment and create a new workspace
~~~~

---

## Autres améliorations

### Validation #4368794 — apache/incubator-gobblin — gobblin-data-management/src/main/java/org/apache/gobblin/data/management/copy/replication/ReplicaHadoopFsEndPoint.java

- Langage : Java | Changement : MODIFY | Licence : Apache License 2.0
- Commit : 11abf9f5f604a90376f73c01ed5e4b73b14c35cf
- Chunk : 6/16 | Source : 512 tokens | Cible : 43 tokens
- Token F1 : baseline 0.0000 → candidat 0.2353 (Δ +0.2353)
- ROUGE-L : baseline 0.0000 → candidat 0.1667 (Δ +0.1667)
- Référence Parquet identique au rapport : True

**Entrée réellement fournie au modèle**

~~~~text
File: gobblin-data-management/src/main/java/org/apache/gobblin/data/management/copy/replication/ReplicaHadoopFsEndPoint.java
Change type: MODIFY
Diff:
@@ -88,7 +88,8 @@ public class ReplicaHadoopFsEndPoint extends HadoopFsEndPoint {
//ReplicationDataValidPathPicker.getValidPaths(fs, this.rc.getPath(), this.rdc);
for (Path p : validPaths) {
- this.allFileStatus.addAll(FileListUtils.listFilesRecursively(fs, p));
+ this.allFileStatus.addAll(
+ FileListUtils.listFilesRecursively(fs, p, super.getPathFilter(), super.isApplyFilterToDirectories()));
}
return this.allFileStatus;
}
@@ -143,8 +144,11 @@ public class ReplicaHadoopFsEndPoint extends HadoopFsEndPoint {
@Override
public String toString() {
- return Objects.toStringHelper(this.getClass()).add("is source", this.isSource()).add("end point name", this.getEndPointName())
- .add("hadoopfs config", this.rc).toString();
+ return Objects.toStringHelper(this.getClass())
+ .add("is source", this.isSource())
+ .add("end point name", this.getEndPointName())
+ .add("hadoopfs config", this.rc)
+ .toString();
}
@Override
@@ -168,23 +172,30 @@ public class ReplicaHadoopFsEndPoint extends HadoopFsEndPoint {
@Override
public boolean equals(Object obj) {
- if (this == obj)
+ if (this == obj) {
return true;
- if (obj == null)
+ }
+ if (obj == null) {
return false;
- if (getClass() != obj.getClass())
+ }
+ if (getClass() != obj.getClass()) {
return false;
+ }
ReplicaHadoopFsEndPoint other = (ReplicaHadoopFsEndPoint) obj;
if (rc == null) {
- if (other.rc != null)
+ if (other.rc != null) {
return false;
- } else if (!rc.equals(other
~~~~

**Message attendu**

~~~~text
[GOBBLIN-381][GOBBLIN-368] Add ability to filter hidden directories for ConfigBasedDatasets
Closes from sv2000/gobblin-381
~~~~

**CodeT5 original**

~~~~text
this.allFileStatus.addAll(FileListUtils.listFilesRecursively(fs, this.rc.getPath(), super.getPathFilter(), super.isApplyFilterToDirectories()));
if (this.rc.equals(other.rc)) {
if (this.rc.equals(other.rc)){
if (this.rc.equals(other.rc)) {
if (this.rc.equals(other.rc))
~~~~

**GitMind pilote**

~~~~text
[gobblin] Copy replication data to a HadoopFsEndPoint
~~~~

---

### Validation #4542000 — alisw/aliphysics — PWGHF/vertexingHF/AliAnalysisTaskHFSimpleVertices.cxx

- Langage : C++ | Changement : MODIFY | Licence : BSD 3-Clause New or Revised License
- Commit : 2fa4bde8e10005965ae253d0971e734b0cb2b683
- Chunk : 2/14 | Source : 512 tokens | Cible : 20 tokens
- Token F1 : baseline 0.0000 → candidat 0.1538 (Δ +0.1538)
- ROUGE-L : baseline 0.0000 → candidat 0.2000 (Δ +0.2000)
- Référence Parquet identique au rapport : True

**Entrée réellement fournie au modèle**

~~~~text
File: PWGHF/vertexingHF/AliAnalysisTaskHFSimpleVertices.cxx
Change type: MODIFY
Diff:
)
{
//
InitDefault();
@@ -160,6 +172,10 @@ AliAnalysisTaskHFSimpleVertices::~AliAnalysisTaskHFSimpleVertices(){
delete fHistDplusVertX;
delete fHistDplusVertY;
delete fHistDplusVertZ;
+ delete fHistLcpKpiVertX;
+ delete fHistLcpKpiVertY;
+ delete fHistLcpKpiVertZ;
+ delete fHistDist12LcpKpi;
delete fHistInvMassD0;
delete fHistPtD0;
delete fHistPtD0Dau0;
@@ -195,6 +211,13 @@ AliAnalysisTaskHFSimpleVertices::~AliAnalysisTaskHFSimpleVertices(){
delete fHistoSumSqImpParDplusDau;
delete fHistCovMatPrimVXX3Prong;
delete fHistCovMatSecVXX3Prong;
+ delete fHistInvMassLc;
+ delete fHistPtLc;
+ delete fHistPtLcDau0;
+ delete fHistPtLcDau1;
+ delete fHistPtLcDau2;
+ delete fHistDecLenLc;
+ delete fHistCosPointLc;
}
delete fOutput;
delete fTrackCuts2pr;
@@ -266,6 +289,28 @@ void AliAnalysisTaskHFSimpleVertices::InitDefault(){
fDzeroCuts[ib][jc]=defaultD0Cuts[ib][jc];
}
}
+
+ fNPtBinsLc = 10;
+ Double_t defaultPtBinsLc[11] = {0., 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 8.0, 12.0, 24.0, 36.0};
+ for (Int_t ib = 0; ib < fNPtBinsLc + 1; ib++)
+ fPtBinLimsLc[ib] = defaultPt
~~~~

**Message attendu**

~~~~text
Adding Lc p K- pi+ to the AliAnalysisTaskHFSimpleVertices
~~~~

**CodeT5 original**

~~~~text
= {0., 1.0, 2.0, 3.0,= {0., 1.0, 2.0, 3.0, 4.0,0., 1.0, 2.0, 4.0, 5.0, 6.0,0., 1.0, 6.0, 8.0, 8.0, 8.0,0., 1.0, 6.0, 8.0
~~~~

**GitMind pilote**

~~~~text
[PWGHF] Add a bunch of reducers to AliAnalysisTaskHFSimpleVertices.cxx to AliAnalysisTaskHFSimpleVertices.cxx
~~~~

---

### Validation #5087377 — ring-lang/ring — ringlibs/naturallib/tests/program14.ring

- Langage : C | Changement : MODIFY | Licence : MIT License
- Commit : 4d2267eeef2b7ad83ee27006d6ef379d756908cf
- Chunk : 2/2 | Source : 72 tokens | Cible : 12 tokens
- Token F1 : baseline 0.1667 → candidat 0.2667 (Δ +0.1000)
- ROUGE-L : baseline 0.0000 → candidat 0.2000 (Δ +0.2000)
- Référence Parquet identique au rapport : True

**Entrée réellement fournie au modèle**

~~~~text
File: ringlibs/naturallib/tests/program14.ring
Change type: MODIFY
Diff:
load "mylanguage.ring"
MyLanguage.RunString('
- i want window and the window title is "Hello World"
+ I want window and the window title is "Hello World"
')
~~~~

**Message attendu**

~~~~text
Update Natural Library - Better Interface.
~~~~

**CodeT5 original**

~~~~text
"mylanguage.ring"
~~~~

**GitMind pilote**

~~~~text
[ringlibs] Update the program14.ring
~~~~

---

### Validation #1136755 — graphcore/tensorflow — tensorflow/lite/kernels/reduce_test.cc

- Langage : C++ | Changement : MODIFY | Licence : Apache License 2.0
- Commit : cb67fef35567298b40ac166b0581cd8ad68e5a3a
- Chunk : 11/21 | Source : 512 tokens | Cible : 24 tokens
- Token F1 : baseline 0.0177 → candidat 0.0909 (Δ +0.0732)
- ROUGE-L : baseline 0.0000 → candidat 0.0000 (Δ +0.0000)
- Référence Parquet identique au rapport : True

**Entrée réellement fournie au modèle**

~~~~text
File: tensorflow/lite/kernels/reduce_test.cc
Change type: MODIFY
Diff:

- std::initializer_list<int> axis, bool keep_dims) {
- input_ = AddInput(input);
- axis_ = AddConstInput(TensorType_INT32, axis, axis_shape);
- output_ = AddOutput(output);
- SetBuiltinOp(BuiltinOperator_REDUCE_ANY, BuiltinOptions_ReducerOptions,
- CreateReducerOptions(builder_, keep_dims).Union());
- BuildInterpreter({GetShape(input_)});
- }
-};
+using AnyOpConstModel = BaseConstOpModel<BuiltinOperator_REDUCE_ANY>;
+using AnyOpDynamicModel = BaseDynamicOpModel<BuiltinOperator_REDUCE_ANY>;
-// Model for the tests case where axis is a dynamic tensor.
-class AnyOpDynamicModel : public BaseOpModel {
- public:
- AnyOpDynamicModel(const TensorData& input, const TensorData& output,
- const TensorData& axis, bool keep_dims) {
- input_ = AddInput(input);
- axis_ = AddInput(axis);
- output_ = AddOutput(output);
- SetBuiltinOp(BuiltinOperator_REDUCE_ANY, BuiltinOptions_ReducerOptions,
- CreateReducerOptions(builder_, keep_dims).Union());
- BuildInterpreter({GetShape(input_)});
- }
-};
+using AllOpConstModel = BaseConstOpModel<BuiltinOperator_REDUCE_ALL>;
+using AllOpDynamicModel = BaseDynamicOpModel<BuiltinOperator_REDUCE_ALL>;
// for quantized Add, the error shouldn't exceed step
template <typename integer_type = int8_t>
@@ -1469,5 +1349,77 @@ TEST(DynamicAnyOpTest, Scalar) {
EXPECT_THAT(m.GetOutput<bool>(), ElementsAreArray({false}));
}
+// Tests for reduce_all
+
+TEST(ConstAllOpTest, NotKeepDims) {
+ std::vector<bool> data = {true, true, true, true, true, false,
+ true, true,
~~~~

**Message attendu**

~~~~text
Add ReduceAll builtin op to TFLite
Converter support will be added in a follow-up cl.
~~~~

**CodeT5 original**

~~~~text
{
+ std::vector<bool> data ={
+ std::vector<bool> data ={
+ std::vector<bool> data.GetOutput<bool>(), ElementsAreArray({false}));
+{
+ std::vector<bool> data.GetOutput<bool>(), ElementsAreArray({false}));
+{
+ std::vector<bool> data.GetOutput<bool>(), ElementsAre
~~~~

**GitMind pilote**

~~~~text
Update reduce_test.cc
~~~~

---

### Validation #1691685 — openservicemesh/osm — tests/e2e/e2e_certmanager_test.go

- Langage : Go | Changement : MODIFY | Licence : Apache License 2.0
- Commit : 202121c8537e5fd4d7c8a85b49d1a5081c338dd4
- Chunk : 2/2 | Source : 149 tokens | Cible : 56 tokens
- Token F1 : baseline 0.0440 → candidat 0.0465 (Δ +0.0026)
- ROUGE-L : baseline 0.0000 → candidat 0.0000 (Δ +0.0000)
- Référence Parquet identique au rapport : True

**Entrée réellement fournie au modèle**

~~~~text
File: tests/e2e/e2e_certmanager_test.go
Change type: MODIFY
Diff:
@@ -15,8 +15,6 @@ var _ = DescribeTier2("1 Client pod -> 1 Server pod test using cert-manager", fu
var ns []string = []string{sourceNs, destNs}
It("Tests HTTP traffic for client pod -> server pod", func() {
- Skip("Needs fix: https://github.com/openservicemesh/osm/issues/1880")
-
// Install OSM
installOpts := td.GetOSMInstallOpts()
installOpts.certManager = "cert-manager"
~~~~

**Message attendu**

~~~~text
fix(e2e): cleanup helm releases in e2e
This change will uninstall all Helm releases in the namespaces being
cleaned up before deleting the namespaces to avoid the namespaces
getting stuck in a Terminating state.
Fixes
~~~~

**CodeT5 original**

~~~~text
= "cert-manager"= td.GetOSMInstallOpts(td.GetOSMInstallOpts(td.GetOSMInstallOpts(td.GetOSMInstallOpts(td.GetOSMInstallOpts(td.GetOSMInstallOpts(td.GetOSMInstallOpts(td.GetOSMInstallOpts(td.GetOSMInstallOpts(td.GetOSMInstallOpts(td.GetOSMInstallOpts(td
~~~~

**GitMind pilote**

~~~~text
Update certmanager_test.go
~~~~

---

## Aucun changement du Token F1

### Validation #4955192 — corona-warn-app/cwa-app-ios — src/xcode/ENA/ENA.xcodeproj/project.pbxproj

- Langage : Swift | Changement : MODIFY | Licence : Apache License 2.0
- Commit : 6420804c7fb049dd63f5b5b84879fca36a4aa9db
- Chunk : 3/18 | Source : 512 tokens | Cible : 5 tokens
- Token F1 : baseline 0.0000 → candidat 0.0000 (Δ +0.0000)
- ROUGE-L : baseline 0.0000 → candidat 0.0000 (Δ +0.0000)
- Référence Parquet identique au rapport : True

**Entrée réellement fournie au modèle**

~~~~text
File: src/xcode/ENA/ENA.xcodeproj/project.pbxproj
Change type: MODIFY
Diff:
APDownloadedPackageTests.swift in Sources */ = {isa = PBXBuildFile; fileRef = A1877CA9248F247D006FEFC0 /* SAPDownloadedPackageTests.swift */; };
FEDCE29E414945F14E7CE576 /* ENStateHandler+State.swift in Sources */ = {isa = PBXBuildFile; fileRef = FEDCE1B8926528ED74CDE1B2 /* ENStateHandler+State.swift */; };
FEDCE50B4AC5E24D4E11AA52 /* RequiresAppDependencies.swift in Sources */ = {isa = PBXBuildFile; fileRef = FEDCE1600374711EC77FF572 /* RequiresAppDependencies.swift */; };
FEDCE6E2763B0BABFADF36BA /* ExposureDetectionViewController+State.swift in Sources */ = {isa = PBXBuildFile; fileRef = FEDCE4BE82DC5BFE90575663 /* ExposureDetectionViewController+State.swift */; };
- FEDCE77AED78E9C25999BB35 /* SceneDelegate+State.swift in Sources */ = {isa = PBXBuildFile; fileRef = FEDCE838D90CB02C55E15237 /* SceneDelegate+State.swift */; };
FEDCECC1B2111AB537AEF7E5 /* HomeInteractor+State.swift in Sources */ = {isa = PBXBuildFile; fileRef = FEDCEC452596E54A041BBCE9 /* HomeInteractor+State.swift */; };
/* End PBXBuildFile section */
01D16C5D24ED69CA007DB387 /* BackgroundAppRefreshViewModelTests.swift */ = {isa = PBXFileReference; lastKnownFileType = sourcecode.swift; path = BackgroundAppRefreshViewModelTests.swift; sourceTree = "<group>"; };
01D
~~~~

**Message attendu**

~~~~text
Simplify state
~~~~

**CodeT5 original**

~~~~text
*/ = { isa == {isa = PBXFileReference;= {isa = PBXFileReference;sourceTree = "<group>"; };sourceTree = "<group>"; };sourceTree = "<group>"; };sourceTree = "<group>"; };sourceTree = "<group>"; };sourceTree = "<group>"; };
01D16C5D24ED
~~~~

**GitMind pilote**

~~~~text
[src] Source code for BackgroundAppRefreshViewModelTests.swift
~~~~

---

### Validation #4717212 — comcast/kuberhealthy — pkg/checks/external/main.go

- Langage : Go | Changement : MODIFY | Licence : Apache License 2.0
- Commit : 196a875934d8f10c8327056e7d85e70dd2631730
- Chunk : 3/6 | Source : 512 tokens | Cible : 8 tokens
- Token F1 : baseline 0.0000 → candidat 0.0000 (Δ +0.0000)
- ROUGE-L : baseline 0.0000 → candidat 0.0000 (Δ +0.0000)
- Référence Parquet identique au rapport : True

**Entrée réellement fournie au modèle**

~~~~text
File: pkg/checks/external/main.go
Change type: MODIFY
Diff:
 errors.New(errorMessage)
case err = <-ext.waitForAllPodsToClear(ext.ctx):
if err != nil {
- return errors.New("failed while waiting for pods to clean up: " + err.Error())
+ ext.cancel() // cancel the watch context, we have timed out
+ errorMessage := "error waiting for pod to clean up: " + err.Error()
+ ext.log(err.Error())
+ return errors.New(errorMessage)
}
}
ext.log("No checker pods exist.")
@@ -279,15 +290,15 @@ func (ext *Checker) RunOnce() error {
select {
case <-timeoutChan:
ext.cancel() // cancel the watch context, we have timed out
- errorMessage := "failed to see pod running within timeout"
- err := ext.deletePod()
- if err != nil {
- errorMessage = errorMessage + " and an error occurred when deleting the pod:" + err.Error()
- }
- return errors.New(errorMessage)
+ ext.cleanup()
+ return errors.New("failed to see pod running within timeout")
case err = <-ext.waitForPodRunning():
if err != nil {
- return errors.New("error when waiting for pod to start: " + err.Error())
+ ext.cancel() // cancel the watch context, we have timed out
+ ext.cleanup()
+ errorMessage := "error when waiting for pod to start: " + err.Error()
+ ext.log(errorMessage + " " + err.Error())
+ return errors.New(errorMessage)
}
ext.log("External check pod is running:", ext.PodName)
}
@@ -300,18 +311,18 @@ func (ext *Checker) RunOnce() error {
ext.log("Waiting for pod status to be reported from pod", ext.PodName, "in namespace", ext.Namespace)
select {
case <-timeoutChan:
- ext.log("Timed out waiting for checker pod to report in")
ext.cancel() // cancel the watch context, we have timed out
- err := ext.deletePod()
- errorMessage := "pod status
~~~~

**Message attendu**

~~~~text
better external check loggig
~~~~

**CodeT5 original**

~~~~text
err := <-ext.waitForAllPodsToClear(ext.ctx):
if errerr != nil {
ext.log(errorMessage)err = <-ext.waitForAllPodsToClear(ext.ctx):
if errerr != nil {
ext.log(errorMessage)" + err.Error()
+err != nil {
ext.log(errorMessage)" + err.Error()
+
~~~~

**GitMind pilote**

~~~~text
[pkg] Remove all checker pods from main.go
~~~~

---

### Validation #4684959 — pistondevelopers/dyon — src/dyon_std/mod.rs

- Langage : Rust | Changement : MODIFY | Licence : Apache License 2.0
- Commit : dab71cb3d7bf0275d56f8de4b85e4235f26acbea
- Chunk : 1/3 | Source : 325 tokens | Cible : 8 tokens
- Token F1 : baseline 0.0000 → candidat 0.0000 (Δ +0.0000)
- ROUGE-L : baseline 0.0000 → candidat 0.0000 (Δ +0.0000)
- Référence Parquet identique au rapport : True

**Entrée réellement fournie au modèle**

~~~~text
File: src/dyon_std/mod.rs
Change type: MODIFY
Diff:
@@ -1578,20 +1578,16 @@ pub(crate) fn has(rt: &mut Runtime) -> Result<(), String> {
Ok(())
}
-// TODO: Can't be rewritten as an external function because it reports errors on arguments.
-pub(crate) fn keys(
- rt: &mut Runtime,
- call: &ast::Call,
-) -> Result<Option<Variable>, String> {
+pub(crate) fn keys(rt: &mut Runtime) -> Result<(), String> {
let obj = rt.stack.pop().expect(TINVOTS);
let res = Variable::Array(Arc::new(match rt.resolve(&obj) {
&Variable::Object(ref obj) => {
obj.keys().map(|k| Variable::Text(k.clone())).collect()
}
- x => return Err(rt.module.error(call.args[0].source_range(),
- &rt.expected(x, "object"), rt))
+ x => return Err(rt.expected_arg(0, x, "object"))
}));
- Ok(Some(res))
+ rt.stack.push(res);
+ Ok(())
}
// TODO: Can't be rewritten as an external function because it reports errors on arguments.
~~~~

**Message attendu**

~~~~text
Make `keys` external function
~~~~

**CodeT5 original**

~~~~text
{
}
-pub(crate) fn has(
- rt:&ast::Call,
-) -> Result<Option<Variable>, String> {
+pub(crate)&ast::Call,
-) -> Result<Option<Variable>, String> {
+pub(crate)&ast::Call,
-) -> Result<Option<Variable>, String> {
+pub(crate) fn
~~~~

**GitMind pilote**

~~~~text
[src] Do not report errors on dyon_std/mod.rs
~~~~

---

### Validation #3635020 — scality/cloudserver — lib/data/external/GCP/GcpApis/mpuHelper.js

- Langage : JavaScript | Changement : MODIFY | Licence : Apache License 2.0
- Commit : 0b9b2037625441cd5a767c000b86e5653cc7e63c
- Chunk : 1/1 | Source : 272 tokens | Cible : 12 tokens
- Token F1 : baseline 0.0000 → candidat 0.0000 (Δ +0.0000)
- ROUGE-L : baseline 0.0000 → candidat 0.0000 (Δ +0.0000)
- Référence Parquet identique au rapport : True

**Entrée réellement fournie au modèle**

~~~~text
File: lib/data/external/GCP/GcpApis/mpuHelper.js
Change type: MODIFY
Diff:
@@ -259,10 +259,11 @@ class MpuHelper {
err);
return next(err);
}
- return next(null, res.Metadata);
+ return next(null, res);
});
},
- (metadata, next) => {
+ (res, next) => {
+ const metadata = res.Metadata;
// copy the final object into the main bucket
const copyMetadata = Object.assign({}, metadata);
copyMetadata['scal-etag'] = aggregateETag;
@@ -272,6 +273,11 @@ class MpuHelper {
Metadata: copyMetadata,
MetadataDirective: 'REPLACE',
CopySource: `${params.MPU}/${copySource}`,
+ ContentType: res.ContentType,
+ CacheControl: res.CacheControl,
+ ContentEncoding: res.ContentEncoding,
+ ContentDisposition: res.ContentDisposition,
+ ContentLanguage: res.ContentLanguage,
};
logger.trace('copyParams', { copyParams });
this.retryCopy(copyParams, (err, res) => {
~~~~

**Message attendu**

~~~~text
bf: CRR to GCP MPU properties
~~~~

**CodeT5 original**

~~~~text
(err, res) => {
logger.trace('retryCopy',(err, res) => {
logger.trace('retryCopy',(err, res) => {
logger.trace('retryCopy',(err, res);
logger.trace('retryCopy', {} ) ;
logger.trace('retryCopy',(err, res);
logger.trace('retryCopy', {} ) ;
logger.trace
~~~~

**GitMind pilote**

~~~~text
[lib] Make sure we don't have a cache control
~~~~

---

### Validation #3564161 — blackducksoftware/synopsys-detect — src/main/java/com/synopsys/integration/detect/tool/detector/impl/DetectExecutableOptions.java

- Langage : Java | Changement : MODIFY | Licence : Apache License 2.0
- Commit : f1b446a2c819466038f19583b902353edc823ae3
- Chunk : 15/17 | Source : 496 tokens | Cible : 14 tokens
- Token F1 : baseline 0.0000 → candidat 0.0000 (Δ +0.0000)
- ROUGE-L : baseline 0.0000 → candidat 0.0000 (Δ +0.0000)
- Référence Parquet identique au rapport : True

**Entrée réellement fournie au modèle**

~~~~text
File: src/main/java/com/synopsys/integration/detect/tool/detector/impl/DetectExecutableOptions.java
Change type: MODIFY
Diff:
@@ -27,6 +27,7 @@ import java.nio.file.Path;
public class DetectExecutableOptions {
private final Path bashUserPath;
private final Path bazelUserPath;
+ private final Path cargoUserPath;
private final Path condaUserPath;
private final Path cpanUserPath;
private final Path cpanmUserPath;
@@ -44,11 +45,13 @@ public class DetectExecutableOptions {
private final Path goUserPath;
private final Path swiftUserPath;
- public DetectExecutableOptions(final Path bashUserPath, final Path bazelUserPath, final Path condaUserPath, final Path cpanUserPath, final Path cpanmUserPath, final Path gradleUserPath, final Path mavenUserPath,
+ public DetectExecutableOptions(final Path bashUserPath, final Path bazelUserPath, final Path cargoUserPath, final Path condaUserPath, final Path cpanUserPath, final Path cpanmUserPath, final Path gradleUserPath,
+ final Path mavenUserPath,
final Path npmUserPath, final Path pearUserPath, final Path pipenvUserPath, final Path pythonUserPath, final Path rebarUserPath, final Path javaUserPath, final Path dockerUserPath, final Path dotnetUserPath,
final Path gitUserPath, final Path goUserPath, final Path swiftUserPath) {
this.bashUserPath = bashUserPath;
this.bazelUserPath = bazelUserPath;
+ this.cargoUserPath = cargoUserPath;
this.condaUserPath = condaUserPath;
this.cpanUserPath = cpanUserPath;
this.cpanmUserPath = cpanmUserPath;
@@ -75,6 +78,10 @@ public class DetectExecutableOptions {
return bazelUserPath;
}
+ public Path getCargoUserPath() {
+ return cargoUserPath;
+ }
+
public Path getCondaUserPath() {
return condaUserPath;
}
~~~~

**Message attendu**

~~~~text
feat(detectable): Created classes necessary to support Cargo
~~~~

**CodeT5 original**

~~~~text
{
this.bashUserPath = bashUserPath;
this.bazelUserPath=bazelUserPath;
this.bazelUserPath=bazelUserPath;
this.cargoUserPath=cargoUserPath;
this.cpanmUserPath=cpanmUserPath;
this.cpanmUserPath=cpanmUserPath;
this.cpanmUserPath=cpanmUserPath;

~~~~

**GitMind pilote**

~~~~text
[java] Use DetectExecutableOptions instead of DetectExecutableOptions.java and DetectExecutableOptions.cpanmUserPath
~~~~

---

## Régressions

### Validation #5156022 — rokucommunity/brighterscript — src/Program.ts

- Langage : TypeScript | Changement : MODIFY | Licence : MIT License
- Commit : 6822e0245729e4b143bbe0b78985543814bd8ed4
- Chunk : 5/5 | Source : 114 tokens | Cible : 13 tokens
- Token F1 : baseline 0.1333 → candidat 0.0000 (Δ -0.1333)
- ROUGE-L : baseline 0.0000 → candidat 0.0000 (Δ +0.0000)
- Référence Parquet identique au rapport : True

**Entrée réellement fournie au modèle**

~~~~text
File: src/Program.ts
Change type: MODIFY
Diff:
 pkgPath.replace(/^[\/\\]+/, '')
};
}
+ /**
+ * Remove any leading `pkg:/` found in the path
+ */
+ private removePkgPrefix(path: string) {
+ return path.replace(/^pkg:\//i, '');
+ }
+
/**
* Ensure source scope is created.
* Note: automatically called internally, and no-op if it exists already.
~~~~

**Message attendu**

~~~~text
Support `pkg:/` paths for `setFile`
~~~~

**CodeT5 original**

~~~~text
*/{
+
~~~~

**GitMind pilote**

~~~~text
[src] Add package prefix to package path
~~~~

---

### Validation #1107561 — graphcore/tensorflow — tensorflow/compiler/plugin/poplar/driver/poplar_executor.cc

- Langage : C++ | Changement : MODIFY | Licence : Apache License 2.0
- Commit : a460189297ce76fceee71aed91e77f0d78c8eb88
- Chunk : 3/7 | Source : 512 tokens | Cible : 95 tokens
- Token F1 : baseline 0.2162 → candidat 0.0870 (Δ -0.1293)
- ROUGE-L : baseline 0.0000 → candidat 0.0690 (Δ +0.0690)
- Référence Parquet identique au rapport : True

**Entrée réellement fournie au modèle**

~~~~text
File: tensorflow/compiler/plugin/poplar/driver/poplar_executor.cc
Change type: MODIFY
Diff:
ptr<char[]>(new char[totalSize]));
+ in_buffer[info.operand_number] =
+ static_cast<void*>(memory_buffer.back().get());
+
+ // Copy into the newly allocated memory.
+ std::memcpy(in_buffer[info.operand_number], buffer, totalSize);
+ number_of_inputs_initialized++;
+
+ // Store the size of each input.
+ in_size[info.operand_number] = info.number_of_elements;
+
+ // These callbacks are called in a random order by poplar so we
+ // need to only call the user provided callback once, after all
+ // of the data has been initialized.
+ if (number_of_inputs_initialized == in_buffer.size()) {
+ functor(in_buffer, in_size, out_buffer[info.parent_instruction]);
+ }
+ };
+ }
+
+ // Create our own free list which we use to allocate all the memory used
+ // by all the tensors.
+ std::list<std::unique_ptr<char[]>> memory_buffer;
+
+ // Allocate the parameters for each of the functors, sorted by the user
+ // instruction which they are created for.
+ std::unordered_map<const HloInstruction*, std::vector<void*>> in_buffers;
+ std::unordered_map<const HloInstruction*, std::vector<std::uint32_t>>
+ in_sizes;
+ std::unordered_map<const HloInstruction*, std::vector<void*>> out_buffer;
+
+ // Track how many inputs have been initialized so far.
+ std::unordered_map<const HloInstruction*, uint32_t>
+ numbers_of_inputs_initialized;
+};
+
} // namespace
PoplarExecutor::TensorControl::TensorControl(size_t size_) {
@@ -3040,57 +3141,10 @@ StatusOr<se::DeviceMemoryBase> Po
~~~~

**Message attendu**

~~~~text
poplar_executor: Refactor UserOpsExecutionState to separate class
Summary: Fixes T29117.
Test Plan: Tests still passing (with AddressSanitizer).
Reviewers: jakeh, #tensorflow, #framework_ip_review_-_any_oss_or_third-party_code_use_has_been_approved, georgep
Maniphest Tasks: T29117
~~~~

**CodeT5 original**

~~~~text
{
@@ -3040,57 +3141,10 @@ StatusOr<se::DeviceMemoryBase> PoplarExecutor::TensorControl::TensorControl(size_t size_){
@@ -3040,57 +3141,10 @@ StatusOr<se::DeviceMemoryBase> PoplarExecutor::TensorControl::TensorControl(size_t size_){
@@ -3040,57
~~~~

**GitMind pilote**

~~~~text
Update poplar_executor.cc
~~~~

---

### Validation #5221891 — swiftpackageindex/swiftpackageindex-server — Tests/AppTests/ErrorReportingTests.swift

- Langage : Swift | Changement : MODIFY | Licence : Apache License 2.0
- Commit : b56fdeeb065a06f64d1cfbcf362f685c0fcf96f7
- Chunk : 1/2 | Source : 512 tokens | Cible : 9 tokens
- Token F1 : baseline 0.0506 → candidat 0.0000 (Δ -0.0506)
- ROUGE-L : baseline 0.0000 → candidat 0.0000 (Δ +0.0000)
- Référence Parquet identique au rapport : True

**Entrée réellement fournie au modèle**

~~~~text
File: Tests/AppTests/ErrorReportingTests.swift
Change type: MODIFY
Diff:
@@ -20,7 +20,7 @@ import XCTVapor
class ErrorReportingTests: AppTestCase {
func test_recordError() async throws {
- let pkg = try savePackage(on: app.db, "1")
+ let pkg = try await savePackageAsync(on: app.db, "1")
try await recordError(database: app.db,
error: AppError.invalidPackageUrl(pkg.id, "foo"),
stage: .ingestion)
@@ -39,7 +39,7 @@ class ErrorReportingTests: AppTestCase {
func test_Ingestor_error_reporting() async throws {
// setup
- try savePackages(on: app.db, ["1", "2"], processingStage: .reconciliation)
+ try await savePackagesAsync(on: app.db, ["1", "2"], processingStage: .reconciliation)
Current.fetchMetadata = { _, _ in throw AppError.invalidPackageUrl(nil, "foo") }
var reportedLevel: AppError.Level? = nil
@@ -59,7 +59,8 @@ class ErrorReportingTests: AppTestCase {
func test_Analyzer_error_reporting() async throws {
// setup
- try savePackages(on: app.db, ["1", "2"].asGithubUrls.asURLs, processingStage: .ingestion)
+ try await savePackagesAsync(on: app.db, ["1", "2"].asGithubUrls.asURLs,
+ processingStage: .ingestion)
Current.fileManager.fileExists = { _ in true }
Current.shell.run = { cmd, path in
if cmd.string == "git tag" { return "1.0.0" }
@@ -88,7 +89,7 @@ class ErrorReportingTests: AppTestCase {
func test_invalidPackageCachePath() async throws {
// setup
- try savePackages(on: app.db, ["1", "2"], processingStage: .ingestion)
+ try await savePackagesAsync(on: app.db, ["1", "2"], processingStage: .ingestion)
// M
~~~~

**Message attendu**

~~~~text
Use savePackage(s)Async
~~~~

**CodeT5 original**

~~~~text
{
func test_recordError(database: app.db,
error: AppError.invalidPackageUrl(pkg.id, "foo"),
stage: .ingestion)"foo"),
stage: .reconciliation)
try await recordError(database:"foo"),
stage: .reconciliation)
try await recordError(database:"foo"),
stage: .reconciliation)
try
~~~~

**GitMind pilote**

~~~~text
Update ErrorReportingTests.swift
~~~~

---

### Validation #353208 — azure/autorest — core/resources/plugin-python.md

- Langage : TypeScript | Changement : MODIFY | Licence : MIT License
- Commit : ce673ce652224cb7e31fe2249532efc7ea337b1f
- Chunk : 1/1 | Source : 154 tokens | Cible : 14 tokens
- Token F1 : baseline 0.1591 → candidat 0.1111 (Δ -0.0480)
- ROUGE-L : baseline 0.1500 → candidat 0.1667 (Δ +0.0167)
- Référence Parquet identique au rapport : True

**Entrée réellement fournie au modèle**

~~~~text
File: core/resources/plugin-python.md
Change type: MODIFY
Diff:
-# Default Configuration - Pythong
+# Default Configuration - Python
The V2 version of the Python Generator.
+``` yaml $(python) && $(v3)
+version: ~3.0.6298
+use-extension:
+ "@autorest/python": "latest"
+try-require: ./readme.python.md
+```
``` yaml $(python) && $(preview) && !isRequested('@autorest/python')
# default the v2 generator to using the last stable @microsoft.azure/autorest-core
~~~~

**Message attendu**

~~~~text
Use latest npm version of for --v3 --python config
~~~~

**CodeT5 original**

~~~~text
@microsoft.azure/autorest-core: "latest"
+version: ~3.0.6298
+use-extension:
+@microsoft.azure/autorest-core: "latest"
+version: ~3.0.6298
+use-extension:
+@microsoft.azure/autorest-core: "latest"
+version: ~3.0.6298

~~~~

**GitMind pilote**

~~~~text
[core] Autorest version
~~~~

---

### Validation #3599661 — imperialcollegelondon/sharpy — sharpy/solvers/nonlinearstaticmultibody.py

- Langage : Python | Changement : MODIFY | Licence : BSD 3-Clause New or Revised License
- Commit : 9f6f855c625a78b17ddd5819c13a89a138ca5e2d
- Chunk : 17/29 | Source : 267 tokens | Cible : 18 tokens
- Token F1 : baseline 0.0290 → candidat 0.0000 (Δ -0.0290)
- ROUGE-L : baseline 0.0000 → candidat 0.0000 (Δ +0.0000)
- Référence Parquet identique au rapport : True

**Entrée réellement fournie au modèle**

~~~~text
File: sharpy/solvers/nonlinearstaticmultibody.py
Change type: MODIFY
Diff:
import ctypes as ct
import numpy as np
-# from sharpy.utils.settings import str2bool
-# import sharpy.utils.solver_interface as solver_interface
from sharpy.utils.solver_interface import solver, BaseSolver, solver_from_string
import sharpy.utils.settings as settings
-# import sharpy.utils.cout_utils as cout
-#
-# import scipy.linalg
import sharpy.structure.utils.xbeamlib as xbeamlib
-# import sharpy.utils.algebra as algebra
-# import h5py as h5
-# import sharpy.utils.h5utils as h5utils
import sharpy.utils.multibody as mb
-# import sharpy.utils.utils_ams as uams
import sharpy.structure.utils.lagrangeconstraints as lagrangeconstraints
-# import matplotlib.pyplot as plt
_BaseStructural = solver_from_string('_BaseStructural')
~~~~

**Message attendu**

~~~~text
Removed all matplotlib imports from the code and/or wrapped in try, expt
~~~~

**CodeT5 original**

~~~~text
sharpy/solvers/nonlinearstaticmultibody.py
Change type: MODIFY
Change:
_BaseStructural= solver_from_string('_BaseStructural')= solver_from_string('_BaseStructural')= solver_from_string('_BaseStructural')= solver_from_string('_BaseStructural')= solver_from_string('_BaseStructural')= solver_from_string('_
~~~~

**GitMind pilote**

~~~~text
[sharpy] Make sure solver_from_string is a string
~~~~

---

## Limites

- 50 exemples constituent un pilote exploratoire, pas une évaluation finale.
- Les métriques lexicales ne remplacent pas un jugement humain de pertinence.
- L'entrée décodée est limitée au chunk enregistré dans le Parquet.
- Le pilote ne permet pas d'affirmer que le modèle comprend sémantiquement le code.


## Synthèse des résultats et décision expérimentale

### Contrôle d'intégrité

- 20 exemples relus sur les 50 exemples de validation déjà évalués.
- Répartition : 5 fortes améliorations, 5 autres améliorations, 5 égalités Token F1 et 5 régressions.
- Les 20 références décodées depuis labels correspondent exactement aux références du rapport d'évaluation.
- Le script a lu uniquement validation/ ; test/ n'a pas été ouvert.
- Attention : les strates sont définies par le delta de Token F1 automatique. « Forte amélioration » ne signifie donc pas « message jugé bon par un humain ».

### Ce que disent réellement les métriques

Sur les 50 exemples :

- Token F1 micro : 0,0357 (baseline) → 0,0921 (candidat).
- Token F1 macro : 0,0379 → 0,1061.
- ROUGE-L macro : 0,0306 → 0,0979.
- 25 exemples progressent en Token F1, 16 sont à égalité et 9 régressent.
- Exact Match : 0/50 pour les deux modèles.
- Le candidat a un Token F1 nul sur 21/50 exemples et un ROUGE-L nul sur 26/50.

Le pilote apprend donc quelque chose par rapport à CodeT5 original, mais la qualité absolue reste faible. Le gain de métriques ne suffit pas à valider les messages produits.

### Défauts observés dans les sorties

1. **Messages centrés sur le fichier plutôt que sur l'intention.** Exemples : Update reduce_test.cc, Update certmanager_test.go, Create a copy of AmazonS3ClientMock.
2. **Intentions inventées ou trop affirmatives.** Pour Add JsonUtilsTest, le candidat écrit « Add a bug in JsonUtilsTest.java » ; le mot « bug » n'est pas justifié par le diff.
3. **Répétition et faible précision.** Exemple : « Update versions.models.versions.py and versions.models.versions.py ».
4. **Compréhension partielle du changement.** Sur le cas HTMLCoin, « Add call contract to rawtransaction.cpp » est proche de l'intention « Add create contract option... », mais reste incomplet.
5. **Messages hors sujet ou insuffisamment informatifs.** Plusieurs sorties décrivent un nom de fichier ou un élément de contexte sans exprimer le changement utile.

Ces observations sont qualitatives et portent sur 20 cas ; elles ne constituent pas encore une notation humaine à grande échelle.

### Cause structurelle confirmée dans le pipeline

Le code actuel confirme une source plausible du problème : chunk_commit_record découpe chaque fichier en fenêtres indépendantes, puis attribue à chaque fenêtre le message global du commit. dataset_builder.py encode une seule fois record.target_message, puis réutilise ces mêmes target_ids pour tous les chunks.

Cela crée des paires supervision entrée/cible parfois incohérentes : un fragment local de 512 tokens peut ne contenir ni le changement principal, ni les autres fichiers qui expliquent le message global. Le modèle est alors poussé à deviner l'intention du commit à partir d'un morceau incomplet. Les sorties centrées sur les chemins de fichiers sont cohérentes avec ce défaut, sans prouver qu'il en est l'unique cause.

### Décision

**Ne pas lancer un nouvel entraînement global et ne pas remplacer immédiatement la stratégie historique.** L'audit commit-level existant indique seulement 38,30 % de fits certains sur train et 40,07 % sur validation ; les cas ambigus portent les bornes hautes à 62,25 % et 63,74 %. La stratégie commit-level seule éliminerait donc une part importante des commits.

La prochaine comparaison utile sera contrôlée :

1. Définir un sous-ensemble de commits qui tiennent intégralement dans 512 tokens avec le tokenizer CodeT5 épinglé.
2. Sur exactement ces mêmes commits, comparer la supervision historique par fenêtres et la supervision commit-level complète.
3. Garder architecture, tokenizer, budget d'entraînement, graine et échantillon de validation identiques ; comparer aussi des exemples jugés à l'aveugle, pas seulement Token F1/ROUGE.
4. Traiter séparément les commits longs : ne pas leur attribuer un message global à chaque fragment sans mécanisme d'agrégation.

Cette comparaison reste conditionnée à la levée des contrôles de provenance/licence et de déduplication déjà ouverts. Aucun entraînement n'est autorisé par cette analyse.

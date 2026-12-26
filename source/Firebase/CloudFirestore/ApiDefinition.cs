using System;
using System.Collections.Generic;

using Foundation;
using ObjCRuntime;
using CoreFoundation;

#pragma warning disable CS8632 // BGen compiles API definitions outside the project nullable context.

namespace Firebase.CloudFirestore
{
	// void (^ _Nullable)(NSError * _Nullable)
	delegate void AddDocumentCompletionHandler ([NullAllowed] NSError error);

	// @interface FIRCollectionReference : FIRQuery
	[DisableDefaultCtor]
	[BaseType (typeof (Query), Name = "FIRCollectionReference")]
	interface CollectionReference
	{
		// @property (readonly, nonatomic, strong) NSString * _Nonnull collectionID;
		[Export ("collectionID", ArgumentSemantic.Strong)]
		string Id { get; }
		
		// @property (readonly, nonatomic, strong) FIRDocumentReference * _Nullable parent;
		[NullAllowed]
		[Export ("parent", ArgumentSemantic.Strong)]
		DocumentReference Parent { get; }

		// @property (readonly, nonatomic, strong) NSString * _Nonnull path;
		[Export ("path", ArgumentSemantic.Strong)]
		string Path { get; }

		// -(FIRDocumentReference * _Nonnull)documentWithAutoID;
		[Export ("documentWithAutoID")]
		DocumentReference CreateDocument ();

		// -(FIRDocumentReference * _Nonnull)documentWithPath:(NSString * _Nonnull)documentPath;
		[Export ("documentWithPath:")]
		DocumentReference GetDocument (string documentPath);

		// -(FIRDocumentReference * _Nonnull)addDocumentWithData:(NSDictionary<NSString *,id> * _Nonnull)data;
		[Export ("addDocumentWithData:")]
		DocumentReference AddDocument (NSDictionary<NSString, NSObject> nsData);

		[Wrap ("AddDocument (data == null ? null : NSDictionary<NSString, NSObject>.FromObjectsAndKeys (System.Linq.Enumerable.ToArray (data.Values), System.Linq.Enumerable.ToArray (data.Keys), data.Keys.Count))")]
		DocumentReference AddDocument (Dictionary<object, object> data);

		// -(FIRDocumentReference * _Nonnull)addDocumentWithData:(NSDictionary<NSString *,id> * _Nonnull)data completion:(void (^ _Nullable)(NSError * _Nullable))completion;
		[Export ("addDocumentWithData:completion:")]
		DocumentReference AddDocument (NSDictionary<NSString, NSObject> nsData, [NullAllowed] AddDocumentCompletionHandler completion);

		[Wrap ("AddDocument (data == null ? null : NSDictionary<NSString, NSObject>.FromObjectsAndKeys (System.Linq.Enumerable.ToArray (data.Values), System.Linq.Enumerable.ToArray (data.Keys), data.Keys.Count), completion)")]
		DocumentReference AddDocument (Dictionary<object, object> data, [NullAllowed] AddDocumentCompletionHandler completion);
	}

	// @interface FIRDocumentChange : NSObject
	[DisableDefaultCtor]
	[BaseType (typeof (NSObject), Name = "FIRDocumentChange")]
	interface DocumentChange
	{
		// @property (readonly, nonatomic) FIRDocumentChangeType type;
		[Export ("type")]
		DocumentChangeType Type { get; }

		// @property (readonly, nonatomic, strong) FIRDocumentSnapshot * _Nonnull document;
		[Export ("document", ArgumentSemantic.Strong)]
		QueryDocumentSnapshot Document { get; }

		// @property (readonly, nonatomic) NSUInteger oldIndex;
		[Export ("oldIndex")]
		nuint OldIndex { get; }

		// @property (readonly, nonatomic) NSUInteger newIndex;
		[Export ("newIndex")]
		nuint NewIndex { get; }
	}

	// typedef void (^FIRDocumentSnapshotBlock)(FIRDocumentSnapshot * _Nullable, NSError * _Nullable);
	delegate void DocumentSnapshotHandler ([NullAllowed] DocumentSnapshot snapshot, [NullAllowed] NSError error);

	// void (^)(NSError * _Nullable)
	delegate void DocumentActionCompletionHandler ([NullAllowed] NSError error);

	// @interface FIRDocumentReference : NSObject
	[DisableDefaultCtor]
	[BaseType (typeof (NSObject), Name = "FIRDocumentReference")]
	interface DocumentReference
	{
		// @property (readonly, nonatomic, strong) NSString * _Nonnull documentID;
		[Export ("documentID", ArgumentSemantic.Strong)]
		string Id { get; }

		// @property (readonly, nonatomic, strong) FIRCollectionReference * _Nonnull parent;
		[Export ("parent", ArgumentSemantic.Strong)]
		CollectionReference Parent { get; }

		// @property (readonly, nonatomic, strong) FIRFirestore * _Nonnull firestore;
		[Export ("firestore", ArgumentSemantic.Strong)]
		Firestore Firestore { get; }

		// @property (readonly, nonatomic, strong) NSString * _Nonnull path;
		[Export ("path", ArgumentSemantic.Strong)]
		string Path { get; }

		// -(FIRCollectionReference * _Nonnull)collectionWithPath:(NSString * _Nonnull)collectionPath;
		[Export ("collectionWithPath:")]
		CollectionReference GetCollection (string collectionPath);

		// -(void)setData:(NSDictionary<NSString *,id> * _Nonnull)documentData;
		[Export ("setData:")]
		void SetData (NSDictionary<NSString, NSObject> nsDocumentData);

		[Wrap ("SetData (documentData == null ? null : NSDictionary<NSString, NSObject>.FromObjectsAndKeys (System.Linq.Enumerable.ToArray (documentData.Values), System.Linq.Enumerable.ToArray (documentData.Keys), documentData.Keys.Count))")]
		void SetData (Dictionary<object, object> documentData);

		// -(void)setData:(NSDictionary<NSString *,id> * _Nonnull)documentData merge:(BOOL)merge;
		[Export ("setData:merge:")]
		void SetData (NSDictionary<NSString, NSObject> nsDocumentData, bool merge);

		[Wrap ("SetData (documentData == null ? null : NSDictionary<NSString, NSObject>.FromObjectsAndKeys (System.Linq.Enumerable.ToArray (documentData.Values), System.Linq.Enumerable.ToArray (documentData.Keys), documentData.Keys.Count), merge)")]
		void SetData (Dictionary<object, object> documentData, bool merge);

		// - (void) setData:(NSDictionary<NSString*, id>*) documentData mergeFields:(NSArray<id>*) mergeFields;
		[Advice ("The mergeFields argument can contain NSString and FieldPath.")]
		[Export ("setData:mergeFields:")]
		void SetData (NSDictionary<NSString, NSObject> nsDocumentData, NSArray mergeFields);

		[Wrap ("SetData (nsDocumentData, NSArray.FromStrings (mergeFields))")]
		void SetData (NSDictionary<NSString, NSObject> nsDocumentData, string [] mergeFields);

		[Wrap ("SetData (nsDocumentData, NSArray.FromNSObjects (mergeFields))")]
		void SetData (NSDictionary<NSString, NSObject> nsDocumentData, FieldPath [] mergeFields);

		[Wrap ("SetData (documentData == null ? null : NSDictionary<NSString, NSObject>.FromObjectsAndKeys (System.Linq.Enumerable.ToArray (documentData.Values), System.Linq.Enumerable.ToArray (documentData.Keys), documentData.Keys.Count), mergeFields)")]
		void SetData (Dictionary<object, object> documentData, NSArray mergeFields);

		[Wrap ("SetData (documentData == null ? null : NSDictionary<NSString, NSObject>.FromObjectsAndKeys (System.Linq.Enumerable.ToArray (documentData.Values), System.Linq.Enumerable.ToArray (documentData.Keys), documentData.Keys.Count), NSArray.FromStrings (mergeFields))")]
		void SetData (Dictionary<object, object> documentData, string [] mergeFields);

		[Wrap ("SetData (documentData == null ? null : NSDictionary<NSString, NSObject>.FromObjectsAndKeys (System.Linq.Enumerable.ToArray (documentData.Values), System.Linq.Enumerable.ToArray (documentData.Keys), documentData.Keys.Count), NSArray.FromNSObjects (mergeFields))")]
		void SetData (Dictionary<object, object> documentData, FieldPath [] mergeFields);

		// -(void)setData:(NSDictionary<NSString *,id> * _Nonnull)documentData completion:(void (^ _Nullable)(NSError * _Nullable))completion;
		[Async]
		[Export ("setData:completion:")]
		void SetData (NSDictionary<NSString, NSObject> nsDocumentData, [NullAllowed] DocumentActionCompletionHandler completion);

		[Async]
		[Wrap ("SetData (documentData == null ? null : NSDictionary<NSString, NSObject>.FromObjectsAndKeys (System.Linq.Enumerable.ToArray (documentData.Values), System.Linq.Enumerable.ToArray (documentData.Keys), documentData.Keys.Count), completion)")]
		void SetData (Dictionary<object, object> documentData, [NullAllowed] DocumentActionCompletionHandler completion);

		// -(void)setData:(NSDictionary<NSString *,id> * _Nonnull)documentData merge:(BOOL)merge completion:(void (^ _Nullable)(NSError * _Nullable))completion;
		[Async]
		[Export ("setData:merge:completion:")]
		void SetData (NSDictionary<NSString, NSObject> nsDocumentData, bool merge, [NullAllowed] DocumentActionCompletionHandler completion);

		[Async]
		[Wrap ("SetData (documentData == null ? null : NSDictionary<NSString, NSObject>.FromObjectsAndKeys (System.Linq.Enumerable.ToArray (documentData.Values), System.Linq.Enumerable.ToArray (documentData.Keys), documentData.Keys.Count), merge, completion)")]
		void SetData (Dictionary<object, object> documentData, bool merge, [NullAllowed] DocumentActionCompletionHandler completion);

		// - (void)setData:(NSDictionary<NSString *, id> *)documentData mergeFields:(NSArray<id>*)mergeFields completion:(nullable void (^)(NSError* _Nullable error))completion;
		[Advice ("The mergeFields argument can contain NSString and FieldPath.")]
		[Async]
		[Export ("setData:mergeFields:completion:")]
		void SetData (NSDictionary<NSString, NSObject> nsDocumentData, NSArray mergeFields, [NullAllowed] DocumentActionCompletionHandler completion);

		[Async]
		[Wrap ("SetData (nsDocumentData, NSArray.FromStrings (mergeFields), completion)")]
		void SetData (NSDictionary<NSString, NSObject> nsDocumentData, string [] mergeFields, [NullAllowed] DocumentActionCompletionHandler completion);

		[Async]
		[Wrap ("SetData (nsDocumentData, NSArray.FromNSObjects (mergeFields), completion)")]
		void SetData (NSDictionary<NSString, NSObject> nsDocumentData, FieldPath [] mergeFields, [NullAllowed] DocumentActionCompletionHandler completion);

		[Async]
		[Wrap ("SetData (documentData == null ? null : NSDictionary<NSString, NSObject>.FromObjectsAndKeys (System.Linq.Enumerable.ToArray (documentData.Values), System.Linq.Enumerable.ToArray (documentData.Keys), documentData.Keys.Count), mergeFields, completion)")]
		void SetData (Dictionary<object, object> documentData, NSArray mergeFields, [NullAllowed] DocumentActionCompletionHandler completion);

		[Async]
		[Wrap ("SetData (documentData == null ? null : NSDictionary<NSString, NSObject>.FromObjectsAndKeys (System.Linq.Enumerable.ToArray (documentData.Values), System.Linq.Enumerable.ToArray (documentData.Keys), documentData.Keys.Count), NSArray.FromStrings (mergeFields), completion)")]
		void SetData (Dictionary<object, object> documentData, string [] mergeFields, [NullAllowed] DocumentActionCompletionHandler completion);

		[Async]
		[Wrap ("SetData (documentData == null ? null : NSDictionary<NSString, NSObject>.FromObjectsAndKeys (System.Linq.Enumerable.ToArray (documentData.Values), System.Linq.Enumerable.ToArray (documentData.Keys), documentData.Keys.Count), NSArray.FromNSObjects (mergeFields), completion)")]
		void SetData (Dictionary<object, object> documentData, FieldPath [] mergeFields, [NullAllowed] DocumentActionCompletionHandler completion);

		// -(void)updateData:(NSDictionary<id,id> * _Nonnull)fields;
		[Export ("updateData:")]
		void UpdateData (NSDictionary<NSObject, NSObject> nsFields);

		[Wrap ("UpdateData (fields == null ? null : NSDictionary<NSObject, NSObject>.FromObjectsAndKeys (System.Linq.Enumerable.ToArray (fields.Values), System.Linq.Enumerable.ToArray (fields.Keys), fields.Keys.Count))")]
		void UpdateData (Dictionary<object, object> fields);

		// -(void)updateData:(NSDictionary<id,id> * _Nonnull)fields completion:(void (^ _Nullable)(NSError * _Nullable))completion;
		[Async]
		[Export ("updateData:completion:")]
		void UpdateData (NSDictionary<NSObject, NSObject> nsFields, [NullAllowed] DocumentActionCompletionHandler completion);

		[Async]
		[Wrap ("UpdateData (fields == null ? null : NSDictionary<NSObject, NSObject>.FromObjectsAndKeys (System.Linq.Enumerable.ToArray (fields.Values), System.Linq.Enumerable.ToArray (fields.Keys), fields.Keys.Count), completion)")]
		void UpdateData (Dictionary<object, object> fields, [NullAllowed] DocumentActionCompletionHandler completion);

		// -(void)deleteDocument;
		[Export ("deleteDocument")]
		void DeleteDocument ();

		// -(void)deleteDocumentWithCompletion:(void (^ _Nullable)(NSError * _Nullable))completion;
		[Async]
		[Export ("deleteDocumentWithCompletion:")]
		void DeleteDocument ([NullAllowed] DocumentActionCompletionHandler completion);

		// -(void)getDocumentWithCompletion:(FIRDocumentSnapshotBlock _Nonnull)completion;
		[Async]
		[Export ("getDocumentWithCompletion:")]
		void GetDocument (DocumentSnapshotHandler completion);

		// -(void)getDocumentWithSource:(FIRFirestoreSource)source completion:(FIRDocumentSnapshotBlock _Nonnull)completion;
		[Export ("getDocumentWithSource:completion:")]
		void GetDocument (FirestoreSource source, DocumentSnapshotHandler completion);

		// -(id<FIRListenerRegistration> _Nonnull)addSnapshotListener:(FIRDocumentSnapshotBlock _Nonnull)listener;
		[Export ("addSnapshotListener:")]
		IListenerRegistration AddSnapshotListener (DocumentSnapshotHandler listener);

		// -(id<FIRListenerRegistration> _Nonnull)addSnapshotListenerWithIncludeMetadataChanges:(BOOL)includeMetadataChanges listener:(FIRDocumentSnapshotBlock _Nonnull)listener;
		[Export ("addSnapshotListenerWithIncludeMetadataChanges:listener:")]
		IListenerRegistration AddSnapshotListener (bool includeMetadataChanges, DocumentSnapshotHandler listener);

		// -(id<FIRListenerRegistration> _Nonnull)addSnapshotListenerWithOptions:(FIRSnapshotListenOptions * _Nonnull)options listener:(FIRDocumentSnapshotBlock _Nonnull)listener;
		[Export ("addSnapshotListenerWithOptions:listener:")]
		IListenerRegistration AddSnapshotListener (SnapshotListenOptions options, DocumentSnapshotHandler listener);
	}

	// @interface FIRDocumentSnapshot : NSObject
	[DisableDefaultCtor]
	[BaseType (typeof (NSObject), Name = "FIRDocumentSnapshot")]
	interface DocumentSnapshot
	{
		// @property (readonly, assign, nonatomic) BOOL exists;
		[Export ("exists")]
		bool Exists { get; }

		// @property (readonly, nonatomic, strong) FIRDocumentReference * _Nonnull reference;
		[Export ("reference", ArgumentSemantic.Strong)]
		DocumentReference Reference { get; }

		// @property (readonly, copy, nonatomic) NSString * _Nonnull documentID;
		[Export ("documentID")]
		string Id { get; }

		// @property (readonly, nonatomic, strong) FIRSnapshotMetadata * _Nonnull metadata;
		[Export ("metadata", ArgumentSemantic.Strong)]
		SnapshotMetadata Metadata { get; }

		// -(NSDictionary<NSString *,id> * _Nonnull)data;
		[NullAllowed]
		[Export ("data")]
		NSDictionary<NSString, NSObject> Data { get; }

		// -(NSDictionary<NSString *,id> * _Nullable)dataWithServerTimestampBehavior:(FIRServerTimestampBehavior)serverTimestampBehavior;
		[return: NullAllowed]
		[Export ("dataWithServerTimestampBehavior:")]
		NSDictionary<NSString, NSObject> GetData (ServerTimestampBehavior serverTimestampBehavior);

		// -(id _Nullable)valueForField:(id _Nonnull)field;
		[return: NullAllowed]
		[Export ("valueForField:")]
		NSObject GetValue (NSObject field);

		// -(id _Nullable)valueForField:(id _Nonnull)field serverTimestampBehavior:(FIRServerTimestampBehavior)serverTimestampBehavior;
		[return: NullAllowed]
		[Export ("valueForField:serverTimestampBehavior:")]
		NSObject GetValue (NSObject field, ServerTimestampBehavior serverTimestampBehavior);

		// -(id _Nullable)objectForKeyedSubscript:(id _Nonnull)key;
		[return: NullAllowed]
		[Export ("objectForKeyedSubscript:")]
		NSObject GetObject (NSObject key);
	}

	// @interface FIRQueryDocumentSnapshot : FIRDocumentSnapshot
	[DisableDefaultCtor]
	[BaseType (typeof (DocumentSnapshot), Name = "FIRQueryDocumentSnapshot")]
	interface QueryDocumentSnapshot {
		// -(NSDictionary<NSString *,id> * _Nonnull)data;
		[New]
		[Export ("data")]
		NSDictionary<NSString, NSObject> Data { get; }

		// -(NSDictionary<NSString *,id> * _Nonnull)dataWithServerTimestampBehavior:(FIRServerTimestampBehavior)serverTimestampBehavior;
		[New]
		[Export ("dataWithServerTimestampBehavior:")]
		NSDictionary<NSString, NSObject> GetData (ServerTimestampBehavior serverTimestampBehavior);
	}

	// @interface FIRFieldPath : NSObject <NSCopying>
	[DisableDefaultCtor]
	[BaseType (typeof (NSObject), Name = "FIRFieldPath")]
	interface FieldPath : INSCopying
	{
		// -(instancetype _Nonnull)initWithFields:(NSArray<NSString *> * _Nonnull)fieldNames;
		[Export ("initWithFields:")]
		NativeHandle Constructor (string [] fieldNames);

		// +(instancetype _Nonnull)documentID;
		[Static]
		[Export ("documentID")]
		FieldPath GetDocumentId ();
	}

	// @interface FIRFieldValue : NSObject
	[DisableDefaultCtor]
	[BaseType (typeof (NSObject), Name = "FIRFieldValue")]
	interface FieldValue
	{
		// FIRFieldValue.h (12.19): preserve native double/int64 overloads.
		[Static]
		[Export ("fieldValueForDoubleMinimum:")]
		FieldValue Minimum (double value);

		[Static]
		[Export ("fieldValueForIntegerMinimum:")]
		FieldValue Minimum (long value);

		[Static]
		[Export ("fieldValueForDoubleMaximum:")]
		FieldValue Maximum (double value);

		[Static]
		[Export ("fieldValueForIntegerMaximum:")]
		FieldValue Maximum (long value);

		// +(instancetype _Nonnull)fieldValueForDelete;
		[Static]
		[Export ("fieldValueForDelete")]
		FieldValue Delete { get; }

		// +(instancetype _Nonnull)fieldValueForServerTimestamp;
		[Static]
		[Export ("fieldValueForServerTimestamp")]
		FieldValue ServerTimestamp { get; }

		// +(instancetype)fieldValueForArrayUnion:(NSArray<id> *)elements;
		[Static]
		[Export ("fieldValueForArrayUnion:")]
		FieldValue FromArrayUnion (NSObject [] elements);

		// +(instancetype)fieldValueForArrayRemove:(NSArray<id> *)elements NS_SWIFT_NAME(arrayRemove(_:));
		[Static]
		[Export ("fieldValueForArrayRemove:")]
		FieldValue FromArrayRemove (NSObject [] elements);

		// +(instancetype _Nonnull)fieldValueForDoubleIncrement:(double)d __attribute__((swift_name("increment(_:)")));
		[Static]
		[Export ("fieldValueForDoubleIncrement:")]
		FieldValue FromDoubleIncrement (double d);

		// +(instancetype _Nonnull)fieldValueForIntegerIncrement:(int64_t)l __attribute__((swift_name("increment(_:)")));
		[Static]
		[Export ("fieldValueForIntegerIncrement:")]
		FieldValue FromIntegerIncrement (long l);

		// +(FIRVectorValue * _Nonnull)vectorWithArray:(NSArray<NSNumber *> * _Nonnull)array;
		[Static]
		[Export ("vectorWithArray:")]
		VectorValue VectorWithArray (NSNumber [] array);
	}

	// @interface FIRVectorValue : NSObject
	[DisableDefaultCtor]
	[BaseType (typeof (NSObject), Name = "FIRVectorValue")]
	interface VectorValue
	{
		// @property (atomic, readonly) NSArray<NSNumber *> * _Nonnull array;
		[Export ("array")]
		NSNumber [] Array { get; }

		// -(instancetype _Nonnull)initWithArray:(NSArray<NSNumber *> * _Nonnull)array;
		[Export ("initWithArray:")]
		NativeHandle Constructor (NSNumber [] array);
	}

	// typedef void (^FIRPipelineSnapshotBlock)(__FIRPipelineSnapshotBridge * _Nullable result, NSError * _Nullable error);
	delegate void PipelineSnapshotHandler ([NullAllowed] PipelineSnapshotBridge result, [NullAllowed] NSError error);

	// typedef void (^FIRRealtimePipelineSnapshotBlock)(__FIRRealtimePipelineSnapshotBridge * _Nullable snapshot, NSError * _Nullable error);
	delegate void RealtimePipelineSnapshotHandler ([NullAllowed] RealtimePipelineSnapshotBridge snapshot, [NullAllowed] NSError error);

	// @interface FIRExprBridge : NSObject
	[DisableDefaultCtor]
	[BaseType (typeof (NSObject), Name = "__FIRExprBridge")]
	interface ExprBridge
	{
	}

	// @interface FIRFieldBridge : FIRExprBridge
	[DisableDefaultCtor]
	[BaseType (typeof (ExprBridge), Name = "__FIRFieldBridge")]
	interface FieldBridge
	{
		// - (id)initWithName:(NSString *)name;
		[Export ("initWithName:")]
		NativeHandle Constructor (string name);

		// - (id)initWithPath:(FIRFieldPath *)path;
		[Export ("initWithPath:")]
		NativeHandle Constructor (FieldPath path);

		// - (NSString *)field_name;
		[Export ("field_name")]
		string FieldName { get; }
	}

	// @interface FIRConstantBridge : FIRExprBridge
	[DisableDefaultCtor]
	[BaseType (typeof (ExprBridge), Name = "__FIRConstantBridge")]
	interface ConstantBridge
	{
		// - (id)init:(id)input;
		[Export ("init:")]
		NativeHandle Constructor (NSObject input);
	}

	// @interface FIRFunctionExprBridge : FIRExprBridge
	[DisableDefaultCtor]
	[BaseType (typeof (ExprBridge), Name = "__FIRFunctionExprBridge")]
	interface FunctionExprBridge
	{
		// - (id)initWithName:(NSString *)name Args:(NSArray<FIRExprBridge *> *)args Options:(NSDictionary<NSString *, FIRExprBridge *> * _Nullable)options;
		[Export ("initWithName:Args:Options:")]
		NativeHandle Constructor (string name, ExprBridge [] args, [NullAllowed] NSDictionary<NSString, NSObject> options);
	}

	[DisableDefaultCtor]
	[BaseType (typeof (ExprBridge), Name = "__FIRVariableBridge")]
	interface VariableBridge
	{
		[Export ("initWithName:")]
		NativeHandle Constructor (string name);
	}

	[DisableDefaultCtor]
	[BaseType (typeof (ExprBridge), Name = "__FIRPipelineExprBridge")]
	interface PipelineExprBridge
	{
		[Export ("initWithStages:")]
		NativeHandle Constructor (StageBridge [] stages);
	}

	// @interface FIRAggregateFunctionBridge : NSObject
	[DisableDefaultCtor]
	[BaseType (typeof (NSObject), Name = "__FIRAggregateFunctionBridge")]
	interface AggregateFunctionBridge
	{
		// - (id)initWithName:(NSString *)name Args:(NSArray<FIRExprBridge *> *)args;
		[Export ("initWithName:Args:")]
		NativeHandle Constructor (string name, ExprBridge [] args);

		// - (id)initWithName:(NSString *)name Args:(NSArray<__FIRExprBridge *> *)args Window:(__FIRWindowSpecBridge *_Nullable)window;
		[Export ("initWithName:Args:Window:")]
		NativeHandle Constructor (string name, ExprBridge [] args, [NullAllowed] WindowSpecBridge window);
	}

	// @interface FIROrderingBridge : NSObject
	[DisableDefaultCtor]
	[BaseType (typeof (NSObject), Name = "__FIROrderingBridge")]
	interface OrderingBridge
	{
		// - (id)initWithExpr:(FIRExprBridge *)expr Direction:(NSString *)direction;
		[Export ("initWithExpr:Direction:")]
		NativeHandle Constructor (ExprBridge expr, string direction);
	}

	// @interface __FIRWindowSpecBridge : NSObject
	[DisableDefaultCtor]
	[BaseType (typeof (NSObject), Name = "__FIRWindowSpecBridge")]
	interface WindowSpecBridge
	{
		// - (id)initWithGroups:(NSArray<__FIRExprBridge *> *)groups sort:(NSArray<__FIROrderingBridge *> *_Nullable)sort preceding:(id _Nullable)preceding following:(id _Nullable)following type:(NSString *_Nullable)type unit:(id _Nullable)unit;
		[Export ("initWithGroups:sort:preceding:following:type:unit:")]
		NativeHandle Constructor (ExprBridge [] groups, [NullAllowed] OrderingBridge [] sort, [NullAllowed] NSObject preceding, [NullAllowed] NSObject following, [NullAllowed] string type, [NullAllowed] NSObject unit);
	}

	// @interface FIRStageBridge : NSObject
	[DisableDefaultCtor]
	[BaseType (typeof (NSObject), Name = "__FIRStageBridge")]
	interface StageBridge
	{
		// @property(nonatomic, readonly) NSString *name;
		[Export ("name")]
		string Name { get; }
	}

	[DisableDefaultCtor]
	[BaseType (typeof (StageBridge), Name = "__FIRSubcollectionSourceStageBridge")]
	interface SubcollectionSourceStageBridge
	{
		[Export ("initWithPath:")]
		NativeHandle Constructor (string path);
	}

	[DisableDefaultCtor]
	[BaseType (typeof (StageBridge), Name = "__FIRDefineStageBridge")]
	interface DefineStageBridge
	{
		[Export ("initWithVariables:")]
		NativeHandle Constructor (NSDictionary<NSString, NSObject> variables);
	}

	[DisableDefaultCtor]
	[BaseType (typeof (StageBridge), Name = "__FIRSearchStageBridge")]
	interface SearchStageBridge
	{
		[Export ("initWithOptions:addFields:select:sort:")]
		NativeHandle Constructor (NSDictionary<NSString, NSObject> options, NSDictionary<NSString, NSObject> addFields, NSDictionary<NSString, NSObject> select, OrderingBridge [] sort);
	}

	// @interface FIRCollectionSourceStageBridge : FIRStageBridge
	[DisableDefaultCtor]
	[BaseType (typeof (StageBridge), Name = "__FIRCollectionSourceStageBridge")]
	interface CollectionSourceStageBridge
	{
		// FIRPipelineBridge.h (12.14): forceIndex is nullable.
		[Export ("initWithRef:firestore:forceIndex:")]
		NativeHandle Constructor (CollectionReference reference, Firestore db, [NullAllowed] string forceIndex);
	}

	// @interface FIRDatabaseSourceStageBridge : FIRStageBridge
	[DisableDefaultCtor]
	[BaseType (typeof (StageBridge), Name = "__FIRDatabaseSourceStageBridge")]
	interface DatabaseSourceStageBridge
	{
		// - (id)init;
		[Export ("init")]
		NativeHandle Constructor ();
	}

	// @interface FIRCollectionGroupSourceStageBridge : FIRStageBridge
	[DisableDefaultCtor]
	[BaseType (typeof (StageBridge), Name = "__FIRCollectionGroupSourceStageBridge")]
	interface CollectionGroupSourceStageBridge
	{
		// FIRPipelineBridge.h (12.14): forceIndex is nullable.
		[Export ("initWithCollectionId:forceIndex:")]
		NativeHandle Constructor (string collectionId, [NullAllowed] string forceIndex);
	}

	// @interface FIRDocumentsSourceStageBridge : FIRStageBridge
	[DisableDefaultCtor]
	[BaseType (typeof (StageBridge), Name = "__FIRDocumentsSourceStageBridge")]
	interface DocumentsSourceStageBridge
	{
		// - (id)initWithDocuments:(NSArray<FIRDocumentReference *> *)documents firestore:(FIRFirestore *)db;
		[Export ("initWithDocuments:firestore:")]
		NativeHandle Constructor (DocumentReference [] documents, Firestore db);
	}

	// @interface FIRWhereStageBridge : FIRStageBridge
	[DisableDefaultCtor]
	[BaseType (typeof (StageBridge), Name = "__FIRWhereStageBridge")]
	interface WhereStageBridge
	{
		// - (id)initWithExpr:(FIRExprBridge *)expr;
		[Export ("initWithExpr:")]
		NativeHandle Constructor (ExprBridge expr);
	}

	// @interface FIRLimitStageBridge : FIRStageBridge
	[DisableDefaultCtor]
	[BaseType (typeof (StageBridge), Name = "__FIRLimitStageBridge")]
	interface LimitStageBridge
	{
		// - (id)initWithLimit:(NSInteger)value;
		[Export ("initWithLimit:")]
		NativeHandle Constructor (nint value);
	}

	// @interface FIROffsetStageBridge : FIRStageBridge
	[DisableDefaultCtor]
	[BaseType (typeof (StageBridge), Name = "__FIROffsetStageBridge")]
	interface OffsetStageBridge
	{
		// - (id)initWithOffset:(NSInteger)value;
		[Export ("initWithOffset:")]
		NativeHandle Constructor (nint value);
	}

	// @interface FIRAddFieldsStageBridge : FIRStageBridge
	[DisableDefaultCtor]
	[BaseType (typeof (StageBridge), Name = "__FIRAddFieldsStageBridge")]
	interface AddFieldsStageBridge
	{
		// - (id)initWithFields:(NSDictionary<NSString *, FIRExprBridge *> *)fields;
		[Export ("initWithFields:")]
		NativeHandle Constructor (NSDictionary<NSString, NSObject> fields);
	}

	// @interface __FIRAddWindowFieldsStageBridge : __FIRStageBridge
	[DisableDefaultCtor]
	[BaseType (typeof (StageBridge), Name = "__FIRAddWindowFieldsStageBridge")]
	interface AddWindowFieldsStageBridge
	{
		// - (id)initWithWindow:(__FIRWindowSpecBridge *)window fields:(NSDictionary<NSString *, __FIRAggregateFunctionBridge *> *)fields options:(NSDictionary<NSString *, __FIRExprBridge *> *_Nullable)options;
		[Internal]
		[Export ("initWithWindow:fields:options:")]
		NativeHandle Constructor (WindowSpecBridge window, NSDictionary fields, [NullAllowed] NSDictionary options);
	}

	// @interface FIRRemoveFieldsStageBridge : FIRStageBridge
	[DisableDefaultCtor]
	[BaseType (typeof (StageBridge), Name = "__FIRRemoveFieldsStageBridge")]
	interface RemoveFieldsStageBridge
	{
		// - (id)initWithFields:(NSArray<NSString *> *)fields;
		[Export ("initWithFields:")]
		NativeHandle Constructor (string [] fields);
	}

	// @interface FIRSelectStageBridge : FIRStageBridge
	[DisableDefaultCtor]
	[BaseType (typeof (StageBridge), Name = "__FIRSelectStageBridge")]
	interface SelectStageBridge
	{
		// - (id)initWithSelections:(NSDictionary<NSString *, FIRExprBridge *> *)selections;
		[Export ("initWithSelections:")]
		NativeHandle Constructor (NSDictionary<NSString, NSObject> selections);
	}

	// @interface FIRDistinctStageBridge : FIRStageBridge
	[DisableDefaultCtor]
	[BaseType (typeof (StageBridge), Name = "__FIRDistinctStageBridge")]
	interface DistinctStageBridge
	{
		// - (id)initWithGroups:(NSDictionary<NSString *, FIRExprBridge *> *)groups;
		[Export ("initWithGroups:")]
		NativeHandle Constructor (NSDictionary<NSString, NSObject> groups);
	}

	// @interface FIRAggregateStageBridge : FIRStageBridge
	[DisableDefaultCtor]
	[BaseType (typeof (StageBridge), Name = "__FIRAggregateStageBridge")]
	interface AggregateStageBridge
	{
		// - (id)initWithAccumulators:(NSDictionary<NSString *, FIRAggregateFunctionBridge *> *)accumulators groups:(NSDictionary<NSString *, FIRExprBridge *> *)groups;
		[Export ("initWithAccumulators:groups:")]
		NativeHandle Constructor (NSDictionary<NSString, NSObject> accumulators, NSDictionary<NSString, NSObject> groups);
	}

	// @interface FIRFindNearestStageBridge : FIRStageBridge
	[DisableDefaultCtor]
	[BaseType (typeof (StageBridge), Name = "__FIRFindNearestStageBridge")]
	interface FindNearestStageBridge
	{
		// - (id)initWithField:(FIRFieldBridge *)field vectorValue:(FIRVectorValue *)vectorValue distanceMeasure:(NSString *)distanceMeasure limit:(NSNumber * _Nullable)limit distanceField:(FIRExprBridge * _Nullable)distanceField;
		[Export ("initWithField:vectorValue:distanceMeasure:limit:distanceField:")]
		NativeHandle Constructor (FieldBridge field, VectorValue vectorValue, string distanceMeasure, [NullAllowed] NSNumber limit, [NullAllowed] ExprBridge distanceField);
	}

	// @interface FIRSorStageBridge : FIRStageBridge
	[DisableDefaultCtor]
	[BaseType (typeof (StageBridge), Name = "__FIRSortStageBridge")]
	interface SortStageBridge
	{
		// - (id)initWithOrderings:(NSArray<id> *)orderings;
		[Export ("initWithOrderings:")]
		NativeHandle Constructor (NSObject [] orderings);
	}

	// @interface FIRReplaceWithStageBridge : FIRStageBridge
	[DisableDefaultCtor]
	[BaseType (typeof (StageBridge), Name = "__FIRReplaceWithStageBridge")]
	interface ReplaceWithStageBridge
	{
		// - (id)initWithExpr:(FIRExprBridge *)expr;
		[Export ("initWithExpr:")]
		NativeHandle Constructor (ExprBridge expr);
	}

	// @interface FIRSampleStageBridge : FIRStageBridge
	[DisableDefaultCtor]
	[BaseType (typeof (StageBridge), Name = "__FIRSampleStageBridge")]
	interface SampleStageBridge
	{
		// - (id)initWithCount:(int64_t)count;
		[Export ("initWithCount:")]
		NativeHandle Constructor (long count);

		// - (id)initWithPercentage:(double)percentage;
		[Export ("initWithPercentage:")]
		NativeHandle Constructor (double percentage);
	}

	// @interface FIRUnionStageBridge : FIRStageBridge
	[DisableDefaultCtor]
	[BaseType (typeof (StageBridge), Name = "__FIRUnionStageBridge")]
	interface UnionStageBridge
	{
		// - (id)initWithOther:(FIRPipelineBridge *)other;
		[Export ("initWithOther:")]
		NativeHandle Constructor (PipelineBridge other);
	}

	// @interface FIRUnnestStageBridge : FIRStageBridge
	[DisableDefaultCtor]
	[BaseType (typeof (StageBridge), Name = "__FIRUnnestStageBridge")]
	interface UnnestStageBridge
	{
		// - (id)initWithField:(FIRExprBridge *)field alias:(FIRExprBridge *)alias indexField:(FIRExprBridge * _Nullable)index_field;
		[Export ("initWithField:alias:indexField:")]
		NativeHandle Constructor (ExprBridge field, ExprBridge alias, [NullAllowed] ExprBridge indexField);
	}

	// @interface FIRRawStageBridge : FIRStageBridge
	[DisableDefaultCtor]
	[BaseType (typeof (StageBridge), Name = "__FIRRawStageBridge")]
	interface RawStageBridge
	{
		// - (id)initWithName:(NSString *)name params:(NSArray<id> *)params options:(NSDictionary<NSString *, FIRExprBridge *> * _Nullable)options;
		[Export ("initWithName:params:options:")]
		NativeHandle Constructor (string name, NSObject [] @params, [NullAllowed] NSDictionary<NSString, NSObject> options);
	}

	// @interface __FIRPipelineResultBridge : NSObject
	[DisableDefaultCtor]
	[BaseType (typeof (NSObject), Name = "__FIRPipelineResultBridge")]
	interface PipelineResultBridge
	{
		// @property(nonatomic, strong, readonly, nullable) FIRDocumentReference *reference;
		[NullAllowed]
		[Export ("reference", ArgumentSemantic.Strong)]
		DocumentReference Reference { get; }

		// @property(nonatomic, copy, readonly, nullable) NSString *documentID;
		[NullAllowed]
		[Export ("documentID")]
		string Id { get; }

		// @property(nonatomic, strong, readonly, nullable) FIRTimestamp *create_time;
		[NullAllowed]
		[Export ("create_time", ArgumentSemantic.Strong)]
		Firebase.Core.Timestamp CreateTime { get; }

		// @property(nonatomic, strong, readonly, nullable) FIRTimestamp *update_time;
		[NullAllowed]
		[Export ("update_time", ArgumentSemantic.Strong)]
		Firebase.Core.Timestamp UpdateTime { get; }

		// - (NSDictionary<NSString *, id> *)data;
		[Export ("data")]
		NSDictionary<NSString, NSObject> Data { get; }

		// - (NSDictionary<NSString *, id> *)dataWithServerTimestampBehavior:(FIRServerTimestampBehavior)serverTimestampBehavior;
		[Export ("dataWithServerTimestampBehavior:")]
		NSDictionary<NSString, NSObject> GetData (ServerTimestampBehavior serverTimestampBehavior);

		// - (nullable id)get:(id)field;
		[return: NullAllowed]
		[Export ("get:")]
		NSObject GetValue (NSObject field);

		// - (nullable id)get:(id)field serverTimestampBehavior:(FIRServerTimestampBehavior)serverTimestampBehavior;
		[return: NullAllowed]
		[Export ("get:serverTimestampBehavior:")]
		NSObject GetValue (NSObject field, ServerTimestampBehavior serverTimestampBehavior);
	}

	// @interface __FIRPipelineResultChangeBridge : NSObject
	[DisableDefaultCtor]
	[BaseType (typeof (NSObject), Name = "__FIRPipelineResultChangeBridge")]
	interface PipelineResultChangeBridge
	{
		// @property(nonatomic, readonly) FIRDocumentChangeType type;
		[Export ("type")]
		DocumentChangeType Type { get; }

		// @property(nonatomic, strong, readonly) __FIRPipelineResultBridge *result;
		[Export ("result", ArgumentSemantic.Strong)]
		PipelineResultBridge Result { get; }

		// @property(nonatomic, readonly) NSUInteger oldIndex;
		[Export ("oldIndex")]
		nuint OldIndex { get; }

		// @property(nonatomic, readonly) NSUInteger newIndex;
		[Export ("newIndex")]
		nuint NewIndex { get; }
	}

	// @interface __FIRPipelineSnapshotBridge : NSObject
	[DisableDefaultCtor]
	[BaseType (typeof (NSObject), Name = "__FIRPipelineSnapshotBridge")]
	interface PipelineSnapshotBridge
	{
		// @property(nonatomic, strong, readonly) NSArray<__FIRPipelineResultBridge *> *results;
		[Export ("results", ArgumentSemantic.Strong)]
		PipelineResultBridge [] Results { get; }

		// @property(nonatomic, strong, readonly) FIRTimestamp *execution_time;
		[Export ("execution_time", ArgumentSemantic.Strong)]
		Firebase.Core.Timestamp ExecutionTime { get; }
	}

	// @interface FIRPipelineBridge : NSObject
	[DisableDefaultCtor]
	[BaseType (typeof (NSObject), Name = "__FIRPipelineBridge")]
	interface PipelineBridge
	{
		// - (id)initWithStages:(NSArray<FIRStageBridge *> *)stages db:(FIRFirestore *)db;
		[Export ("initWithStages:db:")]
		NativeHandle Constructor (StageBridge [] stages, Firestore db);

		[Export ("initWithStages:db:atomic:")]
		NativeHandle Constructor (StageBridge [] stages, Firestore db, bool atomic);

		// - (void)executeWithCompletion:(void (^)(__FIRPipelineSnapshotBridge * _Nullable result, NSError * _Nullable error))completion;
		[Async]
		[Export ("executeWithCompletion:")]
		void Execute (PipelineSnapshotHandler completion);

		// + (NSArray<FIRStageBridge *> *)createStageBridgesFromQuery:(FIRQuery *)query;
		[Static]
		[Export ("createStageBridgesFromQuery:")]
		StageBridge [] CreateStageBridges (Query query);
	}

	// @interface __FIRRealtimePipelineSnapshotBridge : NSObject
	[DisableDefaultCtor]
	[BaseType (typeof (NSObject), Name = "__FIRRealtimePipelineSnapshotBridge")]
	interface RealtimePipelineSnapshotBridge
	{
		// @property(nonatomic, strong, readonly) NSArray<__FIRPipelineResultBridge *> *results;
		[Export ("results", ArgumentSemantic.Strong)]
		PipelineResultBridge [] Results { get; }

		// @property(nonatomic, strong, readonly) NSArray<__FIRPipelineResultChangeBridge *> *changes;
		[Export ("changes", ArgumentSemantic.Strong)]
		PipelineResultChangeBridge [] Changes { get; }

		// @property(nonatomic, strong, readonly) FIRSnapshotMetadata *metadata;
		[Export ("metadata", ArgumentSemantic.Strong)]
		SnapshotMetadata Metadata { get; }
	}

	// @interface __FIRPipelineListenOptionsBridge : NSObject
	[DisableDefaultCtor]
	[BaseType (typeof (NSObject), Name = "__FIRPipelineListenOptionsBridge")]
	interface PipelineListenOptionsBridge
	{
		// @property(nonatomic, readonly) NSString *serverTimestampBehavior;
		[Export ("serverTimestampBehavior")]
		string ServerTimestampBehavior { get; }

		// @property(nonatomic, readonly) BOOL includeMetadata;
		[Export ("includeMetadata")]
		bool IncludeMetadata { get; }

		// @property(nonatomic, readonly) FIRListenSource source;
		[Export ("source")]
		ListenSource Source { get; }

		// - (instancetype)initWithServerTimestampBehavior:(NSString *)serverTimestampBehavior includeMetadata:(BOOL)includeMetadata source:(FIRListenSource)source NS_DESIGNATED_INITIALIZER;
		[DesignatedInitializer]
		[Export ("initWithServerTimestampBehavior:includeMetadata:source:")]
		NativeHandle Constructor (string serverTimestampBehavior, bool includeMetadata, ListenSource source);
	}

	// @interface FIRRealtimePipelineBridge : NSObject
	[DisableDefaultCtor]
	[BaseType (typeof (NSObject), Name = "__FIRRealtimePipelineBridge")]
	interface RealtimePipelineBridge
	{
		// - (id)initWithStages:(NSArray<FIRStageBridge *> *)stages db:(FIRFirestore *)db;
		[Export ("initWithStages:db:")]
		NativeHandle Constructor (StageBridge [] stages, Firestore db);

		// - (id<FIRListenerRegistration>)addSnapshotListenerWithOptions:(__FIRPipelineListenOptionsBridge *)options listener:(void (^)(__FIRRealtimePipelineSnapshotBridge * _Nullable snapshot, NSError * _Nullable error))listener;
		[Export ("addSnapshotListenerWithOptions:listener:")]
		IListenerRegistration AddSnapshotListener (PipelineListenOptionsBridge options, RealtimePipelineSnapshotHandler listener);
	}

	// @interface FIRAggregateField : NSObject
	[DisableDefaultCtor]
	[BaseType (typeof (NSObject), Name = "FIRAggregateField")]
	interface AggregateField
	{
		// +(instancetype _Nonnull)aggregateFieldForCount;
		[Static]
		[Export ("aggregateFieldForCount")]
		AggregateField Count { get; }

		// +(instancetype _Nonnull)aggregateFieldForSumOfField:(NSString * _Nonnull)field;
		[Static]
		[Export ("aggregateFieldForSumOfField:")]
		AggregateField Sum (string field);

		// +(instancetype _Nonnull)aggregateFieldForSumOfFieldPath:(FIRFieldPath * _Nonnull)fieldPath;
		[Static]
		[Export ("aggregateFieldForSumOfFieldPath:")]
		AggregateField Sum (FieldPath fieldPath);

		// +(instancetype _Nonnull)aggregateFieldForAverageOfField:(NSString * _Nonnull)field;
		[Static]
		[Export ("aggregateFieldForAverageOfField:")]
		AggregateField Average (string field);

		// +(instancetype _Nonnull)aggregateFieldForAverageOfFieldPath:(FIRFieldPath * _Nonnull)fieldPath;
		[Static]
		[Export ("aggregateFieldForAverageOfFieldPath:")]
		AggregateField Average (FieldPath fieldPath);
	}

	// typedef void (^FIRAggregateQuerySnapshotBlock)(FIRAggregateQuerySnapshot * _Nullable, NSError * _Nullable);
	delegate void AggregateQuerySnapshotHandler ([NullAllowed] AggregateQuerySnapshot snapshot, [NullAllowed] NSError error);

	// @interface FIRAggregateQuery : NSObject
	[DisableDefaultCtor]
	[BaseType (typeof (NSObject), Name = "FIRAggregateQuery")]
	interface AggregateQuery
	{
		// @property (readonly, nonatomic) FIRQuery * _Nonnull query;
		[Export ("query", ArgumentSemantic.Strong)]
		Query Query { get; }

		// -(void)aggregationWithSource:(FIRAggregateSource)source completion:(void (^ _Nonnull)(FIRAggregateQuerySnapshot * _Nullable, NSError * _Nullable))completion;
		[Async]
		[Export ("aggregationWithSource:completion:")]
		void GetAggregation (AggregateSource source, AggregateQuerySnapshotHandler completion);
	}

	// @interface FIRAggregateQuerySnapshot : NSObject
	[DisableDefaultCtor]
	[BaseType (typeof (NSObject), Name = "FIRAggregateQuerySnapshot")]
	interface AggregateQuerySnapshot
	{
		// @property (readonly, nonatomic) FIRAggregateQuery * _Nonnull query;
		[Export ("query", ArgumentSemantic.Strong)]
		AggregateQuery Query { get; }

		// @property (readonly, nonatomic) NSNumber * _Nonnull count;
		[Export ("count", ArgumentSemantic.Strong)]
		NSNumber Count { get; }

		// -(id _Nonnull)valueForAggregateField:(FIRAggregateField * _Nonnull)aggregateField;
		[Export ("valueForAggregateField:")]
		NSObject GetValue (AggregateField aggregateField);
	}

	// @interface FIRFilter : NSObject
	[BaseType (typeof (NSObject), Name = "FIRFilter")]
	interface Filter
	{
		// +(FIRFilter * _Nonnull)filterWhereField:(NSString * _Nonnull)field isEqualTo:(id _Nonnull)value;
		[Static]
		[Export ("filterWhereField:isEqualTo:")]
		Filter WhereEqualsTo (string field, NSObject nsValue);

		[Static]
		[Wrap ("WhereEqualsTo (field, FromObject (value))")]
		Filter WhereEqualsTo (string field, object value);

		// +(FIRFilter * _Nonnull)filterWhereFieldPath:(FIRFieldPath * _Nonnull)path isEqualTo:(id _Nonnull)value;
		[Static]
		[Export ("filterWhereFieldPath:isEqualTo:")]
		Filter WhereEqualsTo (FieldPath path, NSObject nsValue);

		[Static]
		[Wrap ("WhereEqualsTo (path, FromObject (value))")]
		Filter WhereEqualsTo (FieldPath path, object value);

		// +(FIRFilter * _Nonnull)filterWhereField:(NSString * _Nonnull)field isNotEqualTo:(id _Nonnull)value;
		[Static]
		[Export ("filterWhereField:isNotEqualTo:")]
		Filter WhereNotEqualTo (string field, NSObject nsValue);

		[Static]
		[Wrap ("WhereNotEqualTo (field, FromObject (value))")]
		Filter WhereNotEqualTo (string field, object value);

		// +(FIRFilter * _Nonnull)filterWhereFieldPath:(FIRFieldPath * _Nonnull)path isNotEqualTo:(id _Nonnull)value;
		[Static]
		[Export ("filterWhereFieldPath:isNotEqualTo:")]
		Filter WhereNotEqualTo (FieldPath path, NSObject nsValue);

		[Static]
		[Wrap ("WhereNotEqualTo (path, FromObject (value))")]
		Filter WhereNotEqualTo (FieldPath path, object value);

		// +(FIRFilter * _Nonnull)filterWhereField:(NSString * _Nonnull)field isGreaterThan:(id _Nonnull)value;
		[Static]
		[Export ("filterWhereField:isGreaterThan:")]
		Filter WhereGreaterThan (string field, NSObject nsValue);

		[Static]
		[Wrap ("WhereGreaterThan (field, FromObject (value))")]
		Filter WhereGreaterThan (string field, object value);

		// +(FIRFilter * _Nonnull)filterWhereFieldPath:(FIRFieldPath * _Nonnull)path isGreaterThan:(id _Nonnull)value;
		[Static]
		[Export ("filterWhereFieldPath:isGreaterThan:")]
		Filter WhereGreaterThan (FieldPath path, NSObject nsValue);

		[Static]
		[Wrap ("WhereGreaterThan (path, FromObject (value))")]
		Filter WhereGreaterThan (FieldPath path, object value);

		// +(FIRFilter * _Nonnull)filterWhereField:(NSString * _Nonnull)field isGreaterThanOrEqualTo:(id _Nonnull)value;
		[Static]
		[Export ("filterWhereField:isGreaterThanOrEqualTo:")]
		Filter WhereGreaterThanOrEqualsTo (string field, NSObject nsValue);

		[Static]
		[Wrap ("WhereGreaterThanOrEqualsTo (field, FromObject (value))")]
		Filter WhereGreaterThanOrEqualsTo (string field, object value);

		// +(FIRFilter * _Nonnull)filterWhereFieldPath:(FIRFieldPath * _Nonnull)path isGreaterThanOrEqualTo:(id _Nonnull)value;
		[Static]
		[Export ("filterWhereFieldPath:isGreaterThanOrEqualTo:")]
		Filter WhereGreaterThanOrEqualsTo (FieldPath path, NSObject nsValue);

		[Static]
		[Wrap ("WhereGreaterThanOrEqualsTo (path, FromObject (value))")]
		Filter WhereGreaterThanOrEqualsTo (FieldPath path, object value);

		// +(FIRFilter * _Nonnull)filterWhereField:(NSString * _Nonnull)field isLessThan:(id _Nonnull)value;
		[Static]
		[Export ("filterWhereField:isLessThan:")]
		Filter WhereLessThan (string field, NSObject nsValue);

		[Static]
		[Wrap ("WhereLessThan (field, FromObject (value))")]
		Filter WhereLessThan (string field, object value);

		// +(FIRFilter * _Nonnull)filterWhereFieldPath:(FIRFieldPath * _Nonnull)path isLessThan:(id _Nonnull)value;
		[Static]
		[Export ("filterWhereFieldPath:isLessThan:")]
		Filter WhereLessThan (FieldPath path, NSObject nsValue);

		[Static]
		[Wrap ("WhereLessThan (path, FromObject (value))")]
		Filter WhereLessThan (FieldPath path, object value);

		// +(FIRFilter * _Nonnull)filterWhereField:(NSString * _Nonnull)field isLessThanOrEqualTo:(id _Nonnull)value;
		[Static]
		[Export ("filterWhereField:isLessThanOrEqualTo:")]
		Filter WhereLessThanOrEqualsTo (string field, NSObject nsValue);

		[Static]
		[Wrap ("WhereLessThanOrEqualsTo (field, FromObject (value))")]
		Filter WhereLessThanOrEqualsTo (string field, object value);

		// +(FIRFilter * _Nonnull)filterWhereFieldPath:(FIRFieldPath * _Nonnull)path isLessThanOrEqualTo:(id _Nonnull)value;
		[Static]
		[Export ("filterWhereFieldPath:isLessThanOrEqualTo:")]
		Filter WhereLessThanOrEqualsTo (FieldPath path, NSObject nsValue);

		[Static]
		[Wrap ("WhereLessThanOrEqualsTo (path, FromObject (value))")]
		Filter WhereLessThanOrEqualsTo (FieldPath path, object value);

		// +(FIRFilter * _Nonnull)filterWhereField:(NSString * _Nonnull)field arrayContains:(id _Nonnull)value;
		[Static]
		[Export ("filterWhereField:arrayContains:")]
		Filter WhereArrayContains (string field, NSObject nsValue);

		[Static]
		[Wrap ("WhereArrayContains (field, FromObject (value))")]
		Filter WhereArrayContains (string field, object value);

		// +(FIRFilter * _Nonnull)filterWhereFieldPath:(FIRFieldPath * _Nonnull)path arrayContains:(id _Nonnull)value;
		[Static]
		[Export ("filterWhereFieldPath:arrayContains:")]
		Filter WhereArrayContains (FieldPath path, NSObject nsValue);

		[Static]
		[Wrap ("WhereArrayContains (path, FromObject (value))")]
		Filter WhereArrayContains (FieldPath path, object value);

		// +(FIRFilter * _Nonnull)filterWhereField:(NSString * _Nonnull)field arrayContainsAny:(NSArray<id> * _Nonnull)values;
		[Static]
		[Export ("filterWhereField:arrayContainsAny:")]
		Filter WhereArrayContainsAny (string field, NSObject [] values);

		[Static]
		[Wrap ("WhereArrayContainsAny (field, CloudFirestoreHelper.GetNSObjects (values))")]
		Filter WhereArrayContainsAny (string field, object [] values);

		// +(FIRFilter * _Nonnull)filterWhereFieldPath:(FIRFieldPath * _Nonnull)path arrayContainsAny:(NSArray<id> * _Nonnull)values;
		[Static]
		[Export ("filterWhereFieldPath:arrayContainsAny:")]
		Filter WhereArrayContainsAny (FieldPath path, NSObject [] values);

		[Static]
		[Wrap ("WhereArrayContainsAny (path, CloudFirestoreHelper.GetNSObjects (values))")]
		Filter WhereArrayContainsAny (FieldPath path, object [] values);

		// +(FIRFilter * _Nonnull)filterWhereField:(NSString * _Nonnull)field in:(NSArray<id> * _Nonnull)values;
		[Static]
		[Export ("filterWhereField:in:")]
		Filter WhereFieldIn (string field, NSObject [] values);

		[Static]
		[Wrap ("WhereFieldIn (field, CloudFirestoreHelper.GetNSObjects (values))")]
		Filter WhereFieldIn (string field, object [] values);

		// +(FIRFilter * _Nonnull)filterWhereFieldPath:(FIRFieldPath * _Nonnull)path in:(NSArray<id> * _Nonnull)values;
		[Static]
		[Export ("filterWhereFieldPath:in:")]
		Filter WhereFieldIn (FieldPath path, NSObject [] values);

		[Static]
		[Wrap ("WhereFieldIn (path, CloudFirestoreHelper.GetNSObjects (values))")]
		Filter WhereFieldIn (FieldPath path, object [] values);

		// +(FIRFilter * _Nonnull)filterWhereField:(NSString * _Nonnull)field notIn:(NSArray<id> * _Nonnull)values;
		[Static]
		[Export ("filterWhereField:notIn:")]
		Filter WhereFieldNotIn (string field, NSObject [] values);

		[Static]
		[Wrap ("WhereFieldNotIn (field, CloudFirestoreHelper.GetNSObjects (values))")]
		Filter WhereFieldNotIn (string field, object [] values);

		// +(FIRFilter * _Nonnull)filterWhereFieldPath:(FIRFieldPath * _Nonnull)path notIn:(NSArray<id> * _Nonnull)values;
		[Static]
		[Export ("filterWhereFieldPath:notIn:")]
		Filter WhereFieldNotIn (FieldPath path, NSObject [] values);

		[Static]
		[Wrap ("WhereFieldNotIn (path, CloudFirestoreHelper.GetNSObjects (values))")]
		Filter WhereFieldNotIn (FieldPath path, object [] values);

		// +(FIRFilter * _Nonnull)orFilterWithFilters:(NSArray<FIRFilter *> * _Nonnull)filters;
		[Static]
		[Export ("orFilterWithFilters:")]
		Filter Or (Filter [] filters);

		// +(FIRFilter * _Nonnull)andFilterWithFilters:(NSArray<FIRFilter *> * _Nonnull)filters;
		[Static]
		[Export ("andFilterWithFilters:")]
		Filter And (Filter [] filters);
	}

	// void (^)(id _Nullable result, NSError *_Nullable error)
	delegate void TransactionCompletionHandler ([NullAllowed] NSObject result, [NullAllowed] NSError error);
	// (nullable void (^)(FIRLoadBundleTaskProgress *_Nullable progress, NSError *_Nullable error)
	delegate void LoadBundleCompletionHandler ([NullAllowed] LoadBundleTaskProgress progress, [NullAllowed] NSError error);

	// @interface FIRFirestore : NSObject
	[DisableDefaultCtor]
	[BaseType (typeof (NSObject), Name = "FIRFirestore")]
	interface Firestore
	{
		// extern NSString *const _Nonnull FIRFirestoreErrorDomain;
		[Field ("FIRFirestoreErrorDomain", "__Internal")]
		NSString ErrorDomain { get; }

		// +(instancetype _Nonnull)firestore;
		[Static]
		[Export ("firestore")]
		Firestore SharedInstance { get; }
		 
		// +(instancetype _Nonnull)firestoreForApp:(FIRApp * _Nonnull)app;
		[Static]
		[Export ("firestoreForApp:")]
		Firestore Create (Firebase.Core.App app);

		// +(instancetype _Nonnull)firestoreForApp:(FIRApp * _Nonnull)app database:(NSString * _Nonnull)database;
		[Static]
		[Export ("firestoreForApp:database:")]
		Firestore Create (Firebase.Core.App app, string database);

		// +(instancetype _Nonnull)firestoreForDatabase:(NSString * _Nonnull)database;
		[Static]
		[Export ("firestoreForDatabase:")]
		Firestore Create (string database);

		// @property (copy, nonatomic) FIRFirestoreSettings * _Nonnull settings;
		[Export ("settings", ArgumentSemantic.Copy)]
		FirestoreSettings Settings { get; set; }

		// @property (readonly, nonatomic, strong) FIRApp * _Nonnull app;
		[Export ("app", ArgumentSemantic.Strong)]
		Firebase.Core.App App { get; }

		// @property (nonatomic, readonly, nullable) FIRPersistentCacheIndexManager * _Nullable persistentCacheIndexManager;
		[NullAllowed]
		[Export ("persistentCacheIndexManager")]
		PersistentCacheIndexManager PersistentCacheIndexManager { get; }

		// - (void)setIndexConfigurationFromJSON:(NSString *)json completion:(nullable void (^)(NSError *_Nullable error))completion;
		[Async]
		[Export ("setIndexConfigurationFromJSON:completion:")]
		void SetIndexConfiguration (string json, [NullAllowed] Action<NSError> completion);

		// - (void)setIndexConfigurationFromStream:(NSInputStream *)stream completion:(nullable void (^)(NSError *_Nullable error))completion;
		[Async]
		[Export ("setIndexConfigurationFromStream:completion:")]
		void SetIndexConfiguration (NSInputStream stream, [NullAllowed] Action<NSError> completion);

		// -(FIRCollectionReference * _Nonnull)collectionWithPath:(NSString * _Nonnull)collectionPath;
		[Export ("collectionWithPath:")]
		CollectionReference GetCollection (string collectionPath);

		// -(FIRDocumentReference * _Nonnull)documentWithPath:(NSString * _Nonnull)documentPath;
		[Export ("documentWithPath:")]
		DocumentReference GetDocument (string documentPath);

		// -(FIRQuery * _Nonnull)collectionGroupWithID:(NSString * _Nonnull)collectionID __attribute__((swift_name("collectionGroup(_:)")));
		[Export ("collectionGroupWithID:")]
		Query GetCollectionGroup (string collectionId);

		// -(void)runTransactionWithBlock:(id  _Nullable (^ _Nonnull)(FIRTransaction * _Nonnull, NSError * _Nullable * _Nullable))updateBlock completion:(void (^ _Nonnull)(id _Nullable, NSError * _Nullable))completion;
		[Internal]
		[Export ("runTransactionWithBlock:completion:")]
		void _RunTransaction (Func<Transaction, IntPtr, NSObject?> updateHandler, TransactionCompletionHandler completion);

		// -(void)runTransactionWithOptions:(FIRTransactionOptions * _Nullable)options block:(id  _Nullable (^ _Nonnull)(FIRTransaction * _Nonnull, NSError * _Nullable * _Nullable))updateBlock completion:(void (^ _Nonnull)(id _Nullable, NSError * _Nullable))completion;
		[Internal]
		[Export ("runTransactionWithOptions:block:completion:")]
		void _RunTransaction ([NullAllowed] TransactionOptions options, Func<Transaction, IntPtr, NSObject?> updateHandler, TransactionCompletionHandler completion);

		// -(FIRWriteBatch * _Nonnull)batch;
		[Export ("batch")]
		WriteBatch CreateBatch ();

		[Static]
		[Export ("enableLogging:")]
		void EnableLogging (bool logging);

		// - (void) useEmulatorWithHost:(NSString*) host port:(NSInteger) port;		
		[Export ("useEmulatorWithHost:port:")]
		void UseEmulatorWithHost (string host, nint port);

		// -(void)enableNetworkWithCompletion:(void (^ _Nullable)(NSError * _Nullable))completion;
		[Async]
		[Export ("enableNetworkWithCompletion:")]
		void EnableNetwork ([NullAllowed] Action<NSError> completion);

		// -(void)disableNetworkWithCompletion:(void (^ _Nullable)(NSError * _Nullable))completion;
		[Async]
		[Export ("disableNetworkWithCompletion:")]
		void DisableNetwork ([NullAllowed] Action<NSError> completion);

		// -(void)clearPersistenceWithCompletion:(void (^ _Nullable)(NSError * _Nullable))completion;
		[Async]
		[Export ("clearPersistenceWithCompletion:")]
		void ClearPersistence ([NullAllowed] Action<NSError> completion);

		// -(void)waitForPendingWritesWithCompletion:(void (^ _Nonnull)(NSError * _Nullable))completion;
		[Async]
		[Export ("waitForPendingWritesWithCompletion:")]
		void WaitForPendingWrites (Action<NSError> completion);

		// -(id<FIRListenerRegistration> _Nonnull)addSnapshotsInSyncListener:(void (^ _Nonnull)(void))listener __attribute__((swift_name("addSnapshotsInSyncListener(_:)")));
		[Async]
		[Export ("addSnapshotsInSyncListener:")]
		IListenerRegistration AddSnapshotsInSyncListener (Action listener);

		// -(void)terminateWithCompletion:(void (^ _Nullable)(NSError * _Nullable))completion __attribute__((swift_name("terminate(completion:)")));
		[Async]
		[Export ("terminateWithCompletion:")]
		void Terminate ([NullAllowed] Action<NSError> completion);

		// - (FIRLoadBundleTask *)loadBundle:(NSData *)bundleData;
		[Export ("loadBundle:")]
		LoadBundleTask LoadBundle (NSData bundleData);

		// - (FIRLoadBundleTask *)loadBundle:(NSData *)bundleData completion:(nullable void (^)(FIRLoadBundleTaskProgress *_Nullable progress, NSError *_Nullable error))completion;
		[Export ("loadBundle:completion:")]
		LoadBundleTask LoadBundle (NSData bundleData, [NullAllowed] LoadBundleCompletionHandler completion);

		// - (FIRLoadBundleTask *)loadBundleStream:(NSInputStream *)bundleStream;
		[Export ("loadBundleStream:")]
		LoadBundleTask LoadBundleStream (NSInputStream bundleStream);

		// - (FIRLoadBundleTask *)loadBundleStream:(NSInputStream *)bundleStream completion: (nullable void (^)(FIRLoadBundleTaskProgress *_Nullable progress, NSError *_Nullable error))completion
		[Export ("loadBundleStream:completion:")]
		LoadBundleTask LoadBundleStream (NSInputStream bundleStream, [NullAllowed] LoadBundleCompletionHandler completion);

		// - (void)getQueryNamed:(NSString *)name completion:(void (^)(FIRQuery *_Nullable query))completion
		[Export ("getQueryNamed:completion:")]
		void GetQueryNamed (string name, Action<Query> completion);
	}

	// @interface FIRLoadBundleTaskProgress : NSObject
	[DisableDefaultCtor]
	[BaseType (typeof (NSObject), Name = "FIRLoadBundleTaskProgress")]
	interface LoadBundleTaskProgress {
		// @property(readonly, nonatomic) NSInteger documentsLoaded;
		[Export ("documentsLoaded")]
		nint DocumentsLoaded { get; }

		// @property(readonly, nonatomic) NSInteger totalDocuments;
		[Export ("totalDocuments")]
		nint TotalDocuments { get; }

		// @property(readonly, nonatomic) NSInteger bytesLoaded;
		[Export ("bytesLoaded")]
		nint BytesLoaded { get; }

		// @property(readonly, nonatomic) NSInteger totalBytes;
		[Export ("totalBytes")]
		nint TotalBytes { get; }

		// @property(readonly, nonatomic) FIRLoadBundleTaskState state;
		[Export ("state")]
		LoadBundleTaskState State { get; }
	}

	// @interface FIRLoadBundleTask : NSObject
	[DisableDefaultCtor]
	[BaseType (typeof (NSObject), Name = "FIRLoadBundleTask")]
	interface LoadBundleTask {
		// - (FIRLoadBundleObserverHandle)addObserver:(void (^)(FIRLoadBundleTaskProgress *progress))observer NS_SWIFT_NAME(addObserver(_:));
		[Export ("addObserver:")]
		nint AddObserver (Action<LoadBundleTaskProgress> observer);

		// - (void)removeObserverWithHandle:(FIRLoadBundleObserverHandle)handle
		[Export ("removeObserverWithHandle:")]
		void RemoveObserver (nint handle);

		// - (void)removeAllObservers;
		[Export ("removeAllObservers")]
		void RemoveAllObservers ();
	}

	// @interface FIRFirestoreSettings : NSObject <NSCopying>
	[BaseType (typeof (NSObject), Name = "FIRFirestoreSettings")]
	interface FirestoreSettings : INSCopying
	{
		// extern const int64_t kFIRFirestoreCacheSizeUnlimited __attribute__((swift_name("FirestoreCacheSizeUnlimited")));
		[Field ("kFIRFirestoreCacheSizeUnlimited", "__Internal")]
		long CacheSizeUnlimited { get; }

		// @property (copy, nonatomic) NSString * _Nonnull host;
		[Export ("host")]
		string Host { get; set; }

		// @property (getter = isSSLEnabled, nonatomic) BOOL sslEnabled;
		[Export ("sslEnabled")]
		bool SslEnabled { [Bind ("isSSLEnabled")] get; set; }

		// @property (nonatomic, strong) dispatch_queue_t _Nonnull dispatchQueue;
		[Export ("dispatchQueue", ArgumentSemantic.Strong)]
		DispatchQueue DispatchQueue { get; set; }

		// @property (getter = isPersistenceEnabled, nonatomic) BOOL persistenceEnabled;
		[Export ("persistenceEnabled")]
		bool PersistenceEnabled { [Bind ("isPersistenceEnabled")] get; set; }

		// @property (assign, nonatomic) int64_t cacheSizeBytes;
		[Export ("cacheSizeBytes")]
		long CacheSizeBytes { get; set; }

		// @property(nonatomic, strong) id<FIRLocalCacheSettings, NSObject> _Nonnull cacheSettings;
		[Export ("cacheSettings", ArgumentSemantic.Strong)]
		ILocalCacheSettings CacheSettings { get; set; }
	}

	interface ILocalCacheSettings { }

	// @protocol FIRLocalCacheSettings
	[Protocol (Name = "FIRLocalCacheSettings")]
	interface LocalCacheSettings
	{
	}

	// @interface FIRPersistentCacheSettings : NSObject <NSCopying, FIRLocalCacheSettings>
	[BaseType (typeof (NSObject), Name = "FIRPersistentCacheSettings")]
	interface PersistentCacheSettings : INSCopying, LocalCacheSettings
	{
		// - (instancetype _Nonnull)initWithSizeBytes:(NSNumber * _Nonnull)size;
		[Export ("initWithSizeBytes:")]
		NativeHandle Constructor (NSNumber size);
	}

	interface IMemoryGarbageCollectorSettings { }

	// @protocol FIRMemoryGarbageCollectorSettings
	[Protocol (Name = "FIRMemoryGarbageCollectorSettings")]
	interface MemoryGarbageCollectorSettings
	{
	}

	// @interface FIRMemoryEagerGCSettings : NSObject <NSCopying, FIRMemoryGarbageCollectorSettings>
	[BaseType (typeof (NSObject), Name = "FIRMemoryEagerGCSettings")]
	interface MemoryEagerGCSettings : INSCopying, MemoryGarbageCollectorSettings
	{
	}

	// @interface FIRMemoryLRUGCSettings : NSObject <NSCopying, FIRMemoryGarbageCollectorSettings>
	[BaseType (typeof (NSObject), Name = "FIRMemoryLRUGCSettings")]
	interface MemoryLRUGCSettings : INSCopying, MemoryGarbageCollectorSettings
	{
		// - (instancetype _Nonnull)initWithSizeBytes:(NSNumber * _Nonnull)size;
		[Export ("initWithSizeBytes:")]
		NativeHandle Constructor (NSNumber size);
	}

	// @interface FIRMemoryCacheSettings : NSObject <NSCopying, FIRLocalCacheSettings>
	[BaseType (typeof (NSObject), Name = "FIRMemoryCacheSettings")]
	interface MemoryCacheSettings : INSCopying, LocalCacheSettings
	{
		// - (instancetype _Nonnull)initWithGarbageCollectorSettings:(id<FIRMemoryGarbageCollectorSettings, NSObject> _Nonnull)settings;
		[Export ("initWithGarbageCollectorSettings:")]
		NativeHandle Constructor (IMemoryGarbageCollectorSettings settings);
	}

	// @interface FIRTransactionOptions : NSObject <NSCopying>
	[BaseType (typeof (NSObject), Name = "FIRTransactionOptions")]
	interface TransactionOptions : INSCopying
	{
		// @property(nonatomic, assign) NSInteger maxAttempts;
		[Export ("maxAttempts")]
		nint MaxAttempts { get; set; }
	}

	// @interface FIRPersistentCacheIndexManager : NSObject
	[DisableDefaultCtor]
	[BaseType (typeof (NSObject), Name = "FIRPersistentCacheIndexManager")]
	interface PersistentCacheIndexManager
	{
		// - (void)enableIndexAutoCreation;
		[Export ("enableIndexAutoCreation")]
		void EnableIndexAutoCreation ();

		// - (void)disableIndexAutoCreation;
		[Export ("disableIndexAutoCreation")]
		void DisableIndexAutoCreation ();

		// - (void)deleteAllIndexes;
		[Export ("deleteAllIndexes")]
		void DeleteAllIndexes ();
	}

	// @interface FIRGeoPoint : NSObject <NSCopying>
	[DisableDefaultCtor]
	[BaseType (typeof (NSObject), Name = "FIRGeoPoint")]
	interface GeoPoint : INSCopying
	{
		// -(instancetype _Nonnull)initWithLatitude:(double)latitude longitude:(double)longitude __attribute__((objc_designated_initializer));
		[DesignatedInitializer]
		[Export ("initWithLatitude:longitude:")]
		NativeHandle Constructor (double latitude, double longitude);

		// @property (readonly, nonatomic) double latitude;
		[Export ("latitude")]
		double Latitude { get; }

		// @property (readonly, nonatomic) double longitude;
		[Export ("longitude")]
		double Longitude { get; }
	}

	interface IListenerRegistration { }

	// @protocol FIRListenerRegistration <NSObject>
	[Protocol (Name = "FIRListenerRegistration")]
	interface ListenerRegistration
	{
		// @required -(void)remove;
		[Abstract]
		[Export ("remove")]
		void Remove ();
	}

	// @interface FIRSnapshotListenOptions : NSObject
	[DisableDefaultCtor]
	[BaseType (typeof (NSObject), Name = "FIRSnapshotListenOptions")]
	interface SnapshotListenOptions
	{
		// @property(nonatomic, readonly) FIRListenSource source;
		[Export ("source")]
		ListenSource Source { get; }

		// @property(nonatomic, readonly) BOOL includeMetadataChanges;
		[Export ("includeMetadataChanges")]
		bool IncludeMetadataChanges { get; }

		// - (instancetype _Nonnull)init __attribute__((objc_designated_initializer));
		[DesignatedInitializer]
		[Export ("init")]
		NativeHandle Constructor ();

		// - (FIRSnapshotListenOptions * _Nonnull)optionsWithIncludeMetadataChanges:(BOOL)includeMetadataChanges;
		[Export ("optionsWithIncludeMetadataChanges:")]
		SnapshotListenOptions OptionsWithIncludeMetadataChanges (bool includeMetadataChanges);

		// - (FIRSnapshotListenOptions * _Nonnull)optionsWithSource:(FIRListenSource)source;
		[Export ("optionsWithSource:")]
		SnapshotListenOptions OptionsWithSource (ListenSource source);
	}

	// typedef void (^FIRQuerySnapshotBlock)(FIRQuerySnapshot * _Nullable, NSError * _Nullable);
	delegate void QuerySnapshotHandler ([NullAllowed] QuerySnapshot snapshot, [NullAllowed] NSError error);

	// @interface FIRQuery : NSObject
	[DisableDefaultCtor]
	[BaseType (typeof (NSObject), Name = "FIRQuery")]
	interface Query
	{
		// @property (readonly, nonatomic, strong) FIRFirestore * _Nonnull firestore;
		[Export ("firestore", ArgumentSemantic.Strong)]
		Firestore Firestore { get; }

		// -(void)getDocumentsWithCompletion:(FIRQuerySnapshotBlock _Nonnull)completion;
		[Async]
		[Export ("getDocumentsWithCompletion:")]
		void GetDocuments (QuerySnapshotHandler completion);

		// -(void)getDocumentsWithSource:(FIRFirestoreSource)source completion:(FIRQuerySnapshotBlock _Nonnull)completion;
		[Export ("getDocumentsWithSource:completion:")]
		void GetDocuments (FirestoreSource source, QuerySnapshotHandler completion);

		// -(id<FIRListenerRegistration> _Nonnull)addSnapshotListener:(FIRQuerySnapshotBlock _Nonnull)listener;
		[Export ("addSnapshotListener:")]
		IListenerRegistration AddSnapshotListener (QuerySnapshotHandler listener);

		// -(id<FIRListenerRegistration> _Nonnull)addSnapshotListenerWithIncludeMetadataChanges:(BOOL)includeMetadataChanges listener:(FIRQuerySnapshotBlock _Nonnull)listener;
		[Export ("addSnapshotListenerWithIncludeMetadataChanges:listener:")]
		IListenerRegistration AddSnapshotListener (bool includeMetadataChanges, QuerySnapshotHandler listener);

		// -(id<FIRListenerRegistration> _Nonnull)addSnapshotListenerWithOptions:(FIRSnapshotListenOptions * _Nonnull)options listener:(FIRQuerySnapshotBlock _Nonnull)listener;
		[Export ("addSnapshotListenerWithOptions:listener:")]
		IListenerRegistration AddSnapshotListener (SnapshotListenOptions options, QuerySnapshotHandler listener);

		// -(FIRQuery * _Nonnull)queryWhereFilter:(FIRFilter * _Nonnull)filter;
		[Export ("queryWhereFilter:")]
		Query FilteredBy (Filter filter);

		// -(FIRQuery * _Nonnull)queryWhereField:(NSString * _Nonnull)field isEqualTo:(id _Nonnull)value;
		[Export ("queryWhereField:isEqualTo:")]
		Query WhereEqualsTo (string field, NSObject nsValue);

		[Wrap ("WhereEqualsTo (field, FromObject (value))")]
		Query WhereEqualsTo (string field, object value);

		// -(FIRQuery * _Nonnull)queryWhereFieldPath:(FIRFieldPath * _Nonnull)path isEqualTo:(id _Nonnull)value;
		[Export ("queryWhereFieldPath:isEqualTo:")]
		Query WhereEqualsTo (FieldPath path, NSObject nsValue);

		[Wrap ("WhereEqualsTo (path, FromObject (value))")]
		Query WhereEqualsTo (FieldPath path, object value);

		// -(FIRQuery * _Nonnull)queryWhereField:(NSString * _Nonnull)field isNotEqualTo:(id _Nonnull)value;
		[Export ("queryWhereField:isNotEqualTo:")]
		Query WhereNotEqualTo (string field, NSObject nsValue);

		[Wrap ("WhereNotEqualTo (field, FromObject (value))")]
		Query WhereNotEqualTo (string field, object value);

		// -(FIRQuery * _Nonnull)queryWhereFieldPath:(FIRFieldPath * _Nonnull)path isNotEqualTo:(id _Nonnull)value;
		[Export ("queryWhereFieldPath:isNotEqualTo:")]
		Query WhereNotEqualTo (FieldPath path, NSObject nsValue);

		[Wrap ("WhereNotEqualTo (path, FromObject (value))")]
		Query WhereNotEqualTo (FieldPath path, object value);

		// -(FIRQuery * _Nonnull)queryWhereField:(NSString * _Nonnull)field isLessThan:(id _Nonnull)value;
		[Export ("queryWhereField:isLessThan:")]
		Query WhereLessThan (string field, NSObject nsValue);

		[Wrap ("WhereLessThan (field, FromObject (value))")]
		Query WhereLessThan (string field, object value);

		// -(FIRQuery * _Nonnull)queryWhereFieldPath:(FIRFieldPath * _Nonnull)path isLessThan:(id _Nonnull)value;
		[Export ("queryWhereFieldPath:isLessThan:")]
		Query WhereLessThan (FieldPath path, NSObject nsValue);

		[Wrap ("WhereLessThan (path, FromObject (value))")]
		Query WhereLessThan (FieldPath path, object value);

		// -(FIRQuery * _Nonnull)queryWhereField:(NSString * _Nonnull)field isLessThanOrEqualTo:(id _Nonnull)value;
		[Export ("queryWhereField:isLessThanOrEqualTo:")]
		Query WhereLessThanOrEqualsTo (string field, NSObject nsValue);

		[Wrap ("WhereLessThanOrEqualsTo (field, FromObject (value))")]
		Query WhereLessThanOrEqualsTo (string field, object value);

		// -(FIRQuery * _Nonnull)queryWhereFieldPath:(FIRFieldPath * _Nonnull)path isLessThanOrEqualTo:(id _Nonnull)value;
		[Export ("queryWhereFieldPath:isLessThanOrEqualTo:")]
		Query WhereLessThanOrEqualsTo (FieldPath path, NSObject nsValue);

		[Wrap ("WhereLessThanOrEqualsTo (path, FromObject (value))")]
		Query WhereLessThanOrEqualsTo (FieldPath path, object value);

		// -(FIRQuery * _Nonnull)queryWhereField:(NSString * _Nonnull)field isGreaterThan:(id _Nonnull)value;
		[Export ("queryWhereField:isGreaterThan:")]
		Query WhereGreaterThan (string field, NSObject nsValue);

		[Wrap ("WhereGreaterThan (field, FromObject (value))")]
		Query WhereGreaterThan (string field, object value);

		// -(FIRQuery * _Nonnull)queryWhereFieldPath:(FIRFieldPath * _Nonnull)path isGreaterThan:(id _Nonnull)value;
		[Export ("queryWhereFieldPath:isGreaterThan:")]
		Query WhereGreaterThan (FieldPath path, NSObject nsValue);

		[Wrap ("WhereGreaterThan (path, FromObject (value))")]
		Query WhereGreaterThan (FieldPath path, object value);

		// -(FIRQuery * _Nonnull)queryWhereField:(NSString * _Nonnull)field isGreaterThanOrEqualTo:(id _Nonnull)value;
		[Export ("queryWhereField:isGreaterThanOrEqualTo:")]
		Query WhereGreaterThanOrEqualsTo (string field, NSObject nsValue);

		[Wrap ("WhereGreaterThanOrEqualsTo (field, FromObject (value))")]
		Query WhereGreaterThanOrEqualsTo (string field, object value);

		// -(FIRQuery * _Nonnull)queryWhereFieldPath:(FIRFieldPath * _Nonnull)path isGreaterThanOrEqualTo:(id _Nonnull)value;
		[Export ("queryWhereFieldPath:isGreaterThanOrEqualTo:")]
		Query WhereGreaterThanOrEqualsTo (FieldPath path, NSObject nsValue);

		[Wrap ("WhereGreaterThanOrEqualsTo (path, FromObject (value))")]
		Query WhereGreaterThanOrEqualsTo (FieldPath path, object value);

		// - (FIRQuery *)queryWhereField:(NSString *)field arrayContains:(id) value;
		[Export ("queryWhereField:arrayContains:")]
		Query WhereArrayContains (string path, NSObject nsValue);

		[Wrap ("WhereArrayContains (path, FromObject (value))")]
		Query WhereArrayContains (string path, object value);

		// - (FIRQuery *)queryWhereFieldPath:(FIRFieldPath *)path arrayContains:(id) value;
		[Export ("queryWhereFieldPath:arrayContains:")]
		Query WhereArrayContains (FieldPath path, NSObject nsValue);

		[Wrap ("WhereArrayContains (path, FromObject (value))")]
		Query WhereArrayContains (FieldPath path, object value);

		// -(FIRQuery * _Nonnull)queryWhereField:(NSString * _Nonnull)field arrayContainsAny:(NSArray<id> * _Nonnull)values __attribute__((swift_name("whereField(_:arrayContainsAny:)")));
		[Export ("queryWhereField:arrayContainsAny:")]
		Query WhereArrayContainsAny (string field, NSObject [] values);

		[Wrap ("WhereArrayContainsAny (field, CloudFirestoreHelper.GetNSObjects (values))")]
		Query WhereArrayContainsAny(string field, object [] values);

		// -(FIRQuery * _Nonnull)queryWhereFieldPath:(FIRFieldPath * _Nonnull)path arrayContainsAny:(NSArray<id> * _Nonnull)values __attribute__((swift_name("whereField(_:arrayContainsAny:)")));
		[Export ("queryWhereFieldPath:arrayContainsAny:")]
		Query WhereArrayContainsAny(FieldPath path, NSObject [] values);

		[Wrap ("WhereArrayContainsAny (path, CloudFirestoreHelper.GetNSObjects (values))")]
		Query WhereArrayContainsAny(FieldPath path, object [] values);

		// -(FIRQuery * _Nonnull)queryWhereField:(NSString * _Nonnull)field in:(NSArray<id> * _Nonnull)values __attribute__((swift_name("whereField(_:in:)")));
		[Export ("queryWhereField:in:")]
		Query WhereFieldIn (string field, NSObject [] values);

		[Wrap ("WhereFieldIn (field, CloudFirestoreHelper.GetNSObjects (values))")]
		Query WhereFieldIn (string field, object [] values);

		// -(FIRQuery * _Nonnull)queryWhereFieldPath:(FIRFieldPath * _Nonnull)path in:(NSArray<id> * _Nonnull)values __attribute__((swift_name("whereField(_:in:)")));
		[Export ("queryWhereFieldPath:in:")]
		Query WhereFieldIn (FieldPath path, NSObject [] values);

		[Wrap ("WhereFieldIn (path, CloudFirestoreHelper.GetNSObjects (values))")]
		Query WhereFieldIn (FieldPath path, object [] values);

		// -(FIRQuery * _Nonnull)queryWhereField:(NSString * _Nonnull)field notIn:(NSArray<id> * _Nonnull)values;
		[Export ("queryWhereField:notIn:")]
		Query WhereFieldNotIn (string field, NSObject [] values);

		[Wrap ("WhereFieldNotIn (field, CloudFirestoreHelper.GetNSObjects (values))")]
		Query WhereFieldNotIn (string field, object [] values);

		// -(FIRQuery * _Nonnull)queryWhereFieldPath:(FIRFieldPath * _Nonnull)path notIn:(NSArray<id> * _Nonnull)values;
		[Export ("queryWhereFieldPath:notIn:")]
		Query WhereFieldNotIn (FieldPath path, NSObject [] values);

		[Wrap ("WhereFieldNotIn (path, CloudFirestoreHelper.GetNSObjects (values))")]
		Query WhereFieldNotIn (FieldPath path, object [] values);

		// -(FIRQuery * _Nonnull)queryFilteredUsingPredicate:(NSPredicate * _Nonnull)predicate;
		[Export ("queryFilteredUsingPredicate:")]
		Query FilteredBy (NSPredicate predicate);

		// -(FIRQuery * _Nonnull)queryOrderedByField:(NSString * _Nonnull)field;
		[Export ("queryOrderedByField:")]
		Query OrderedBy (string field);

		// -(FIRQuery * _Nonnull)queryOrderedByFieldPath:(FIRFieldPath * _Nonnull)path;
		[Export ("queryOrderedByFieldPath:")]
		Query OrderedBy (FieldPath path);

		// -(FIRQuery * _Nonnull)queryOrderedByField:(NSString * _Nonnull)field descending:(BOOL)descending;
		[Export ("queryOrderedByField:descending:")]
		Query OrderedBy (string field, bool descending);

		// -(FIRQuery * _Nonnull)queryOrderedByFieldPath:(FIRFieldPath * _Nonnull)path descending:(BOOL)descending;
		[Export ("queryOrderedByFieldPath:descending:")]
		Query OrderedBy (FieldPath path, bool descending);

		// -(FIRQuery * _Nonnull)queryLimitedTo:(NSInteger)limit;
		[Export ("queryLimitedTo:")]
		Query LimitedTo (nint limit);

		// -(FIRQuery * _Nonnull)queryLimitedToLast:(NSInteger)limit __attribute__((swift_name("limit(toLast:)")));
		[Export ("queryLimitedToLast:")]
		Query LimitedToLast (nint limit);

		// -(FIRQuery * _Nonnull)queryStartingAtDocument:(FIRDocumentSnapshot * _Nonnull)document;
		[Export ("queryStartingAtDocument:")]
		Query StartingAt (DocumentSnapshot document);

		// -(FIRQuery * _Nonnull)queryStartingAtValues:(NSArray * _Nonnull)fieldValues;
		[Export ("queryStartingAtValues:")]
		Query StartingAt (NSObject [] nsFieldValues);

		[Wrap ("StartingAt (CloudFirestoreHelper.GetNSObjects (fieldValues))")]
		Query StartingAt (object [] fieldValues);

		// -(FIRQuery * _Nonnull)queryStartingAfterDocument:(FIRDocumentSnapshot * _Nonnull)document;
		[Export ("queryStartingAfterDocument:")]
		Query StartingAfter (DocumentSnapshot document);

		// -(FIRQuery * _Nonnull)queryStartingAfterValues:(NSArray * _Nonnull)fieldValues;
		[Export ("queryStartingAfterValues:")]
		Query StartingAfter (NSObject [] nsFieldValues);

		[Wrap ("StartingAfter (CloudFirestoreHelper.GetNSObjects (fieldValues))")]
		Query StartingAfter (object [] fieldValues);

		// -(FIRQuery * _Nonnull)queryEndingBeforeDocument:(FIRDocumentSnapshot * _Nonnull)document;
		[Export ("queryEndingBeforeDocument:")]
		Query EndingBefore (DocumentSnapshot document);

		// -(FIRQuery * _Nonnull)queryEndingBeforeValues:(NSArray * _Nonnull)fieldValues;
		[Export ("queryEndingBeforeValues:")]
		Query EndingBefore (NSObject [] nsFieldValues);

		[Wrap ("EndingBefore (CloudFirestoreHelper.GetNSObjects (fieldValues))")]
		Query EndingBefore (object [] fieldValues);

		// -(FIRQuery * _Nonnull)queryEndingAtDocument:(FIRDocumentSnapshot * _Nonnull)document;
		[Export ("queryEndingAtDocument:")]
		Query EndingAt (DocumentSnapshot document);

		// -(FIRQuery * _Nonnull)queryEndingAtValues:(NSArray * _Nonnull)fieldValues;
		[Export ("queryEndingAtValues:")]
		Query EndingAt (NSObject [] nsFieldValues);

		[Wrap ("EndingAt (CloudFirestoreHelper.GetNSObjects (fieldValues))")]
		Query EndingAt (object [] fieldValues);

		// @property (readonly, nonatomic) FIRAggregateQuery * _Nonnull count;
		[Export ("count", ArgumentSemantic.Strong)]
		AggregateQuery Count { get; }

		// -(FIRAggregateQuery * _Nonnull)aggregate:(NSArray<FIRAggregateField *> * _Nonnull)aggregateFields;
		[Export ("aggregate:")]
		AggregateQuery Aggregate (AggregateField [] aggregateFields);
	}

	// @interface FIRQuerySnapshot : NSObject
	[DisableDefaultCtor]
	[BaseType (typeof (NSObject), Name = "FIRQuerySnapshot")]
	interface QuerySnapshot
	{
		// @property (readonly, nonatomic, strong) FIRQuery * _Nonnull query;
		[Export ("query", ArgumentSemantic.Strong)]
		Query Query { get; }

		// @property (readonly, nonatomic, strong) FIRSnapshotMetadata * _Nonnull metadata;
		[Export ("metadata", ArgumentSemantic.Strong)]
		SnapshotMetadata Metadata { get; }

		// @property (readonly, getter = isEmpty, nonatomic) BOOL empty;
		[Export ("isEmpty")]
		bool IsEmpty { get; }

		// @property (readonly, nonatomic) NSInteger count;
		[Export ("count")]
		nint Count { get; }

		// @property (readonly, nonatomic, strong) NSArray<FIRDocumentSnapshot *> * _Nonnull documents;
		[Export ("documents", ArgumentSemantic.Strong)]
		QueryDocumentSnapshot [] Documents { get; }

		// @property (readonly, nonatomic, strong) NSArray<FIRDocumentChange *> * _Nonnull documentChanges;
		[Export ("documentChanges", ArgumentSemantic.Strong)]
		DocumentChange [] DocumentChanges { get; }

		// -(NSArray<FIRDocumentChange *> * _Nonnull)documentChangesWithIncludeMetadataChanges:(BOOL)includeMetadataChanges;
		[Export ("documentChangesWithIncludeMetadataChanges:")]
		DocumentChange [] GetDocumentChanges (bool includeMetadataChanges);
	}

	// @interface FIRSnapshotMetadata : NSObject
	[DisableDefaultCtor]
	[BaseType (typeof (NSObject), Name = "FIRSnapshotMetadata")]
	interface SnapshotMetadata
	{
		// @property (readonly, getter = hasPendingWrites, assign, nonatomic) BOOL pendingWrites;
		[Export ("hasPendingWrites")]
		bool HasPendingWrites { get; }

		// @property (readonly, getter = isFromCache, assign, nonatomic) BOOL fromCache;
		[Export ("isFromCache")]
		bool IsFromCache { get; }
	}

	// @interface FIRTransaction : NSObject
	[DisableDefaultCtor]
	[BaseType (typeof (NSObject), Name = "FIRTransaction")]
	interface Transaction
	{
		// -(FIRTransaction * _Nonnull)setData:(NSDictionary<NSString *,id> * _Nonnull)data forDocument:(FIRDocumentReference * _Nonnull)document;
		[Export ("setData:forDocument:")]
		Transaction SetData (NSDictionary<NSString, NSObject> nsData, DocumentReference document);

		[Wrap ("SetData (data == null ? null : NSDictionary<NSString, NSObject>.FromObjectsAndKeys (System.Linq.Enumerable.ToArray (data.Values), System.Linq.Enumerable.ToArray (data.Keys), data.Keys.Count), document)")]
		Transaction SetData (Dictionary<object, object> data, DocumentReference document);

		// -(FIRTransaction * _Nonnull)setData:(NSDictionary<NSString *,id> * _Nonnull)data forDocument:(FIRDocumentReference * _Nonnull)document merge:(BOOL)merge;
		[Export ("setData:forDocument:merge:")]
		Transaction SetData (NSDictionary<NSString, NSObject> nsData, DocumentReference document, bool merge);

		[Wrap ("SetData (data == null ? null : NSDictionary<NSString, NSObject>.FromObjectsAndKeys (System.Linq.Enumerable.ToArray (data.Values), System.Linq.Enumerable.ToArray (data.Keys), data.Keys.Count), document, merge)")]
		Transaction SetData (Dictionary<object, object> data, DocumentReference document, bool merge);

		// - (FIRTransaction*) setData:(NSDictionary<NSString*, id>*)data forDocument:(FIRDocumentReference*)document mergeFields:(NSArray<id>*)mergeFields
		[Advice ("The mergeFields argument can contain NSString and FieldPath.")]
		[Export ("setData:forDocument:mergeFields:")]
		Transaction SetData (NSDictionary<NSString, NSObject> nsData, DocumentReference document, NSArray mergeFields);

		[Wrap ("SetData (nsData, document, NSArray.FromStrings (mergeFields))")]
		Transaction SetData (NSDictionary<NSString, NSObject> nsData, DocumentReference document, string [] mergeFields);

		[Wrap ("SetData (nsData, document, NSArray.FromNSObjects (mergeFields))")]
		Transaction SetData (NSDictionary<NSString, NSObject> nsData, DocumentReference document, FieldPath [] mergeFields);

		[Wrap ("SetData (data == null ? null : NSDictionary<NSString, NSObject>.FromObjectsAndKeys (System.Linq.Enumerable.ToArray (data.Values), System.Linq.Enumerable.ToArray (data.Keys), data.Keys.Count), document, mergeFields)")]
		Transaction SetData (Dictionary<object, object> data, DocumentReference document, NSArray mergeFields);

		[Wrap ("SetData (data == null ? null : NSDictionary<NSString, NSObject>.FromObjectsAndKeys (System.Linq.Enumerable.ToArray (data.Values), System.Linq.Enumerable.ToArray (data.Keys), data.Keys.Count), document, NSArray.FromStrings (mergeFields))")]
		Transaction SetData (Dictionary<object, object> data, DocumentReference document, string [] mergeFields);

		[Wrap ("SetData (data == null ? null : NSDictionary<NSString, NSObject>.FromObjectsAndKeys (System.Linq.Enumerable.ToArray (data.Values), System.Linq.Enumerable.ToArray (data.Keys), data.Keys.Count), document, NSArray.FromNSObjects (mergeFields))")]
		Transaction SetData (Dictionary<object, object> data, DocumentReference document, FieldPath [] mergeFields);

		// -(FIRTransaction * _Nonnull)updateData:(NSDictionary<id,id> * _Nonnull)fields forDocument:(FIRDocumentReference * _Nonnull)document;
		[Export ("updateData:forDocument:")]
		Transaction UpdateData (NSDictionary<NSObject, NSObject> nsFields, DocumentReference document);

		[Wrap ("UpdateData (fields == null ? null : NSDictionary<NSObject, NSObject>.FromObjectsAndKeys (System.Linq.Enumerable.ToArray (fields.Values), System.Linq.Enumerable.ToArray (fields.Keys), fields.Keys.Count), document)")]
		Transaction UpdateData (Dictionary<object, object> fields, DocumentReference document);

		// -(FIRTransaction * _Nonnull)deleteDocument:(FIRDocumentReference * _Nonnull)document;
		[Export ("deleteDocument:")]
		Transaction DeleteDocument (DocumentReference document);

		// -(FIRDocumentSnapshot * _Nullable)getDocument:(FIRDocumentReference * _Nonnull)document error:(NSError * _Nullable * _Nullable)error;
		[return: NullAllowed]
		[Export ("getDocument:error:")]
		DocumentSnapshot GetDocument (DocumentReference document, [NullAllowed] out NSError error);
	}

	// void (^)(NSError *_Nullable error)
	delegate void CommitCompletionHandler ([NullAllowed] NSError error);

	// @interface FIRWriteBatch : NSObject
	[DisableDefaultCtor]
	[BaseType (typeof (NSObject), Name = "FIRWriteBatch")]
	interface WriteBatch
	{
		// -(FIRWriteBatch * _Nonnull)setData:(NSDictionary<NSString *,id> * _Nonnull)data forDocument:(FIRDocumentReference * _Nonnull)document;
		[Export ("setData:forDocument:")]
		WriteBatch SetData (NSDictionary<NSString, NSObject> nsData, DocumentReference document);

		[Wrap ("SetData (data == null ? null : NSDictionary<NSString, NSObject>.FromObjectsAndKeys (System.Linq.Enumerable.ToArray (data.Values), System.Linq.Enumerable.ToArray (data.Keys), data.Keys.Count), document)")]
		WriteBatch SetData (Dictionary<object, object> data, DocumentReference document);

		// -(FIRWriteBatch * _Nonnull)setData:(NSDictionary<NSString *,id> * _Nonnull)data forDocument:(FIRDocumentReference * _Nonnull)document merge:(BOOL)merge;
		[Export ("setData:forDocument:merge:")]
		WriteBatch SetData (NSDictionary<NSString, NSObject> nsData, DocumentReference document, bool merge);

		[Wrap ("SetData (data == null ? null : NSDictionary<NSString, NSObject>.FromObjectsAndKeys (System.Linq.Enumerable.ToArray (data.Values), System.Linq.Enumerable.ToArray (data.Keys), data.Keys.Count), document, merge)")]
		WriteBatch SetData (Dictionary<object, object> data, DocumentReference document, bool merge);

		// - (FIRWriteBatch *)setData:(NSDictionary<NSString *, id> *)data forDocument:(FIRDocumentReference*)document mergeFields:(NSArray<id>*)mergeFields
		[Advice ("The mergeFields argument can contain NSString and FieldPath.")]
		[Export ("setData:forDocument:mergeFields:")]
		WriteBatch SetData (NSDictionary<NSString, NSObject> nsData, DocumentReference document, NSArray mergeFields);

		[Wrap ("SetData (nsData, document, NSArray.FromStrings (mergeFields))")]
		WriteBatch SetData (NSDictionary<NSString, NSObject> nsData, DocumentReference document, string [] mergeFields);

		[Wrap ("SetData (nsData, document, NSArray.FromNSObjects (mergeFields))")]
		WriteBatch SetData (NSDictionary<NSString, NSObject> nsData, DocumentReference document, FieldPath [] mergeFields);

		[Wrap ("SetData (data == null ? null : NSDictionary<NSString, NSObject>.FromObjectsAndKeys (System.Linq.Enumerable.ToArray (data.Values), System.Linq.Enumerable.ToArray (data.Keys), data.Keys.Count), document, mergeFields)")]
		WriteBatch SetData (Dictionary<object, object> data, DocumentReference document, NSArray mergeFields);

		[Wrap ("SetData (data == null ? null : NSDictionary<NSString, NSObject>.FromObjectsAndKeys (System.Linq.Enumerable.ToArray (data.Values), System.Linq.Enumerable.ToArray (data.Keys), data.Keys.Count), document, NSArray.FromStrings (mergeFields))")]
		WriteBatch SetData (Dictionary<object, object> data, DocumentReference document, string [] mergeFields);

		[Wrap ("SetData (data == null ? null : NSDictionary<NSString, NSObject>.FromObjectsAndKeys (System.Linq.Enumerable.ToArray (data.Values), System.Linq.Enumerable.ToArray (data.Keys), data.Keys.Count), document, NSArray.FromNSObjects (mergeFields))")]
		WriteBatch SetData (Dictionary<object, object> data, DocumentReference document, FieldPath [] mergeFields);

		// -(FIRWriteBatch * _Nonnull)updateData:(NSDictionary<id,id> * _Nonnull)fields forDocument:(FIRDocumentReference * _Nonnull)document;
		[Export ("updateData:forDocument:")]
		WriteBatch UpdateData (NSDictionary<NSObject, NSObject> nsFields, DocumentReference document);

		[Wrap ("UpdateData (fields == null ? null : NSDictionary<NSObject, NSObject>.FromObjectsAndKeys (System.Linq.Enumerable.ToArray (fields.Values), System.Linq.Enumerable.ToArray (fields.Keys), fields.Keys.Count), document)")]
		WriteBatch UpdateData (Dictionary<object, object> fields, DocumentReference document);

		// -(FIRWriteBatch * _Nonnull)deleteDocument:(FIRDocumentReference * _Nonnull)document;
		[Export ("deleteDocument:")]
		WriteBatch DeleteDocument (DocumentReference document);

		// -(void)commit;
		[Export ("commit")]
		void Commit ();

		// -(void)commitWithCompletion:(void (^ _Nonnull)(NSError * _Nullable))completion;
		[Async]
		[Export ("commitWithCompletion:")]
		void Commit ([NullAllowed] CommitCompletionHandler completion);
	}
	// Additional BSON value types exported by FirebaseFirestoreInternal 13.2.0.
	[DisableDefaultCtor]
	[BaseType (typeof (NSObject), Name = "FIRBSONObjectId")]
	interface BsonObjectId : INSCopying
	{
		[Export ("initWithValue:")]
		NativeHandle Constructor (string value);
		[Export ("value", ArgumentSemantic.Copy)]
		string Value { get; }
	}

	[DisableDefaultCtor]
	[BaseType (typeof (NSObject), Name = "FIRBSONTimestamp")]
	interface BsonTimestamp : INSCopying
	{
		[Export ("initWithSeconds:increment:")]
		NativeHandle Constructor (uint seconds, uint increment);
		[Export ("seconds")]
		uint Seconds { get; }
		[Export ("increment")]
		uint Increment { get; }
	}

	[DisableDefaultCtor]
	[BaseType (typeof (NSObject), Name = "FIRBlob")]
	interface Blob : INSCopying
	{
		[Export ("subtype")]
		byte Subtype { get; }
		[Export ("bytes", ArgumentSemantic.Copy)]
		NSData Bytes { get; }
		[Static]
		[Export ("blobWithBytes:")]
		Blob FromBytes (NSData bytes);
		[Static]
		[Export ("blobWithBSONBinary:")]
		Blob FromBsonBinary (NSData bytes);
		[Static]
		[Export ("blobWithBSONBinary:subtype:")]
		Blob FromBsonBinary (NSData bytes, byte subtype);
		[Export ("compare:")]
		NSComparisonResult Compare (Blob other);
	}

	[DisableDefaultCtor]
	[BaseType (typeof (NSObject), Name = "FIRDecimal128Value")]
	interface Decimal128Value : INSCopying
	{
		[Export ("initWithValue:")]
		NativeHandle Constructor (string value);
		[Export ("value", ArgumentSemantic.Copy)]
		string Value { get; }
	}

	[DisableDefaultCtor]
	[BaseType (typeof (NSObject), Name = "FIRInt32Value")]
	interface Int32Value : INSCopying
	{
		[Export ("initWithValue:")]
		NativeHandle Constructor (int value);
		[Export ("value")]
		int Value { get; }
	}

	[DisableDefaultCtor]
	[BaseType (typeof (NSObject), Name = "FIRMaxKey")]
	interface MaxKey
	{
		[Static]
		[Export ("shared")]
		MaxKey SharedInstance { get; }
	}

	[DisableDefaultCtor]
	[BaseType (typeof (NSObject), Name = "FIRMinKey")]
	interface MinKey
	{
		[Static]
		[Export ("shared")]
		MinKey SharedInstance { get; }
	}

	[DisableDefaultCtor]
	[BaseType (typeof (NSObject), Name = "FIRRegexValue")]
	interface RegexValue : INSCopying
	{
		[Export ("initWithPattern:options:")]
		NativeHandle Constructor (string pattern, string options);
		[Export ("pattern", ArgumentSemantic.Copy)]
		string Pattern { get; }
		[Export ("options", ArgumentSemantic.Copy)]
		string Options { get; }
	}

	[DisableDefaultCtor]
	[BaseType (typeof (StageBridge), Name = "__FIRLiteralsSourceStageBridge")]
	interface LiteralsSourceStageBridge
	{
		[Internal]
		[Export ("initWithData:")]
		NativeHandle Constructor (NSDictionary [] data);
	}

	[DisableDefaultCtor]
	[BaseType (typeof (StageBridge), Name = "__FIRDeleteStageBridge")]
	interface DeleteStageBridge
	{
		[Export ("init")]
		NativeHandle Constructor ();
	}

	[DisableDefaultCtor]
	[BaseType (typeof (StageBridge), Name = "__FIRUpdateStageBridge")]
	interface UpdateStageBridge
	{
		[Internal]
		[Export ("initWithFields:")]
		NativeHandle Constructor (NSDictionary fields);
	}

	[DisableDefaultCtor]
	[BaseType (typeof (StageBridge), Name = "__FIRInsertStageBridge")]
	interface InsertStageBridge
	{
		[Export ("initWithCollectionPath:documentIdExpression:")]
		NativeHandle Constructor ([NullAllowed] string collectionPath, [NullAllowed] ExprBridge documentIdExpression);
	}

	[DisableDefaultCtor]
	[BaseType (typeof (StageBridge), Name = "__FIRUpsertStageBridge")]
	interface UpsertStageBridge
	{
		[Internal]
		[Export ("initWithAdditionalFields:collectionPath:documentIdExpression:")]
		NativeHandle Constructor (NSDictionary additionalFields, [NullAllowed] string collectionPath, [NullAllowed] ExprBridge documentIdExpression);
	}

}
